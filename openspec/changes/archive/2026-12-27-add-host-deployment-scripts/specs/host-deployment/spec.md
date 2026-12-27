# Host deployment delta

## Purpose

Let a host operator install and launch a temporary Footman runtime and connect Pi in a trusted guest environment to that runtime.

## ADDED Requirements

### Requirement: Temporary working-tree installation
The deployment command SHALL build Footman from the invoking script's checkout as it exists on disk and install the built wheel into an isolated Python environment in a fresh temporary host directory. It SHALL report the absolute installation directory only on success and SHALL NOT start the service.

#### Scenario: Deploy locally edited source
- **WHEN** the operator deploys a checkout with a local change to packaged source
- **THEN** the installed package includes that change regardless of Git staging and stdout reports the new installation directory
- **AND** any earlier installation remains unchanged

#### Scenario: Deployment cannot complete
- **WHEN** building or installing the wheel fails
- **THEN** deployment exits nonzero with a diagnostic, reports no usable installation path on stdout, and does not start the service

### Requirement: Explicit foreground host launch
The launch command SHALL run Footman from the explicitly selected installation with the explicitly supplied operator TOML, in the foreground, preserving the service's exit status and diagnostic streams. It SHALL NOT build, install, or modify configuration.

#### Scenario: Launch a selected installation
- **WHEN** the operator supplies a valid installation and TOML
- **THEN** the selected installed service runs in the foreground using that TOML and retains its existing IPv4 loopback listener behavior

#### Scenario: Installation or configuration is unusable
- **WHEN** the selected executable or configuration is missing or invalid
- **THEN** launch fails with a nonzero status and diagnostic without falling back to an ambient installation or default configuration

### Requirement: Pi guest connection guide
The documentation SHALL provide a copyable Pi Streamable HTTP configuration example and discovery instructions for a trusted guest reaching the host. A project skill discoverable by Pi SHALL point to that guide. Neither script SHALL write Pi configuration or configure network forwarding.

#### Scenario: Discover the host tool from a guest
- **WHEN** the operator configures Pi with the documented guest-reachable URL and the guest already has a route to the service
- **THEN** following the guide discovers Footman's existing tool from Pi without requiring a tool invocation
- **AND** the example distinguishes the guest endpoint from the host listener and does not require exposing the listener beyond the trusted deployment boundary
