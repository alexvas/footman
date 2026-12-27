## ADDED Requirements

### Requirement: Footman wheels record build provenance
Every distributable Footman wheel SHALL contain `build-info.json` with `version` matching its package metadata and `commit` identifying the observed full Git `HEAD` commit or `unknown`. Missing Git provenance SHALL NOT by itself prevent a build. The record describes observed origins, not a frozen or reproducible source tree.

#### Scenario: Build from an observed clean checkout
- **WHEN** a wheel is built directly from a Git checkout with resolvable `HEAD` and no staged changes, unstaged changes, or untracked non-ignored files
- **THEN** the record contains the full Git commit object ID of the observed `HEAD` and omits `source`

#### Scenario: Build from a checkout with local changes
- **WHEN** a wheel is built directly from a Git checkout with resolvable `HEAD` and staged changes, unstaged changes, or untracked non-ignored files
- **THEN** the record contains the full Git commit object ID of the observed `HEAD` and `source` set to `working-tree`
- **AND** `commit` denotes the base revision, not the exact packaged contents, and deployment continues to build the on-disk source without changing the Git index

#### Scenario: Git provenance is unavailable
- **WHEN** the build cannot establish source provenance from its own checkout or a carried source record
- **THEN** the wheel still includes `build-info.json` with `commit` set to `unknown`, without a `source` field or a commit borrowed from an enclosing unrelated repository

### Requirement: Source distribution preserves observed provenance
The Footman source distribution SHALL carry the source provenance observed when it was built. A wheel built from that distribution SHALL use the carried source fields when no source checkout is available, while taking `version` from the wheel's own package metadata.

#### Scenario: Build a wheel through an intermediate source distribution
- **WHEN** an sdist is built from a Git checkout and a wheel is then built from that sdist without access to the original checkout
- **THEN** the wheel record retains the original full `HEAD` commit and `working-tree` marker if present, rather than replacing them with `unknown` or borrowing a revision from the wheel builder's surroundings

#### Scenario: Build a wheel from a source distribution of unknown provenance
- **WHEN** Git provenance was unavailable at sdist creation and a wheel is built from that sdist without a source checkout
- **THEN** the wheel record reports `commit` as `unknown` and omits `source`

### Requirement: Installed CLI reports build provenance
`footman --build-info` SHALL report provenance from the selected installation without requiring configuration, accessing a source checkout, or starting the MCP service.

#### Scenario: Read installed provenance outside the source checkout
- **WHEN** an installed executable with a valid build record is invoked with `--build-info`
- **THEN** the command writes the installed record, including `version`, as JSON to stdout and exits successfully, including when `commit` is `unknown`
- **AND** the current directory and its Git state do not affect the reported record

#### Scenario: Installed provenance is unavailable
- **WHEN** an executable is invoked with `--build-info` and its installed build record is missing, unreadable, or invalid
- **THEN** the command exits nonzero with a diagnostic on stderr and reports no provenance on stdout
- **AND** the command does not substitute provenance from another installation or a local checkout
