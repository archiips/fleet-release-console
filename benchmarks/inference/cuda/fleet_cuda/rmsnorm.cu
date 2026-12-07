#include <torch/extension.h>
#include <ATen/cuda/CUDAContext.h>
#include <c10/cuda/CUDAGuard.h>
#include <c10/cuda/CUDAException.h>

#include <cmath>
#include <limits>

namespace {
constexpr int threads = 256;

template <typename Scalar>
__global__ void fleet_rmsnorm_kernel(const Scalar* input, const Scalar* weight,
                                     Scalar* output, int width, float epsilon) {
    const auto offset = static_cast<int64_t>(blockIdx.x) * width;
    __shared__ float sums[threads];
    float local = 0;
    for (int i = threadIdx.x; i < width; i += blockDim.x) {
        const auto value = static_cast<float>(input[offset + i]);
        local += value * value;
    }
    sums[threadIdx.x] = local;
    __syncthreads();
    for (int stride = threads / 2; stride > 0; stride /= 2) {
        if (threadIdx.x < stride) sums[threadIdx.x] += sums[threadIdx.x + stride];
        __syncthreads();
    }
    const auto scale = rsqrtf(sums[0] / width + epsilon);
    for (int i = threadIdx.x; i < width; i += blockDim.x) {
        const Scalar normalized = static_cast<Scalar>(static_cast<float>(input[offset + i]) * scale);
        output[offset + i] = static_cast<Scalar>(static_cast<float>(normalized) * static_cast<float>(weight[i]));
    }
}
}

torch::Tensor rmsnorm(torch::Tensor input, torch::Tensor weight, double epsilon) {
    TORCH_CHECK(input.is_cuda() && weight.is_cuda() && input.device() == weight.device(),
                "input and weight must be on the same CUDA device");
    TORCH_CHECK(input.is_contiguous() && weight.is_contiguous(), "expected contiguous tensors");
    TORCH_CHECK(input.dim() >= 1 && weight.dim() == 1 && input.size(-1) == weight.numel(),
                "weight must match the input's last dimension");
    TORCH_CHECK(input.scalar_type() == weight.scalar_type(), "expected matching dtypes");
    TORCH_CHECK(input.scalar_type() == at::kFloat || input.scalar_type() == at::kHalf ||
                input.scalar_type() == at::kBFloat16, "expected float32, float16, or bfloat16");
    TORCH_CHECK(std::isfinite(epsilon) && epsilon > 0, "epsilon must be finite and positive");
    const c10::cuda::CUDAGuard guard(input.device());
    auto output = torch::empty_like(input);
    if (input.numel() == 0) return output;
    const auto width = input.size(-1);
    const auto rows = input.numel() / width;
    TORCH_CHECK(width <= std::numeric_limits<int>::max() && rows <= std::numeric_limits<int>::max(),
                "tensor exceeds kernel dimensions");
    AT_DISPATCH_FLOATING_TYPES_AND2(at::kHalf, at::kBFloat16, input.scalar_type(), "fleet_rmsnorm", [&] {
        fleet_rmsnorm_kernel<scalar_t><<<rows, threads, 0, at::cuda::getCurrentCUDAStream()>>>(
            input.data_ptr<scalar_t>(), weight.data_ptr<scalar_t>(), output.data_ptr<scalar_t>(),
            static_cast<int>(width), static_cast<float>(epsilon));
    });
    C10_CUDA_KERNEL_LAUNCH_CHECK();
    return output;
}

PYBIND11_MODULE(TORCH_EXTENSION_NAME, module) {
    module.def("rmsnorm", &rmsnorm, "Fleet CUDA RMSNorm");
}
