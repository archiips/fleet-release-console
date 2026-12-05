# Fleet Release Console

Fleet Release Console is a local-first dashboard for rolling out configuration changes to a small device fleet. It deploys a change to one device, checks its health against a device on the previous configuration, and pauses the release if the change causes a regression. A local LLM investigates the incident and points the operator to the evidence. The operator can restore the prior configuration and verify recovery from the same dashboard.

The design uses two USB-connected Raspberry Pi Pico 2 boards for measurable device behavior and a Python simulator for the rest of the fleet. The project is at the design stage.

- [Product and system design](docs/design.md)
- [Simulation, integrations, and hardware budget](docs/simulation-and-integrations.md)
