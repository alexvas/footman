## ADDED Requirements

### Requirement: Exact Git ownership exception for snapshot capture
The dispatcher SHALL honor only an effective, literal `safe.directory` entry in the service account's normal global Git configuration that exactly matches the canonical operator-configured repository path. Snapshot Git commands SHALL remain isolated from all other global or system settings and caller-provided Git environment overrides.

#### Scenario: Operator explicitly trusts the selected checkout
- **WHEN** Git would otherwise refuse the selected checkout solely because of ownership and the global trust list contains its exact canonical path after the last empty reset
- **THEN** snapshot Git commands can access that checkout subject to ordinary permissions and snapshot validation
- **AND** export still uses the staged contents without executing hooks or filters

#### Scenario: No effective exact approval
- **WHEN** the exact entry is missing, cleared, or cannot be established, including when only a wildcard, directory-wide pattern, noncanonical alias or non-global entry matches
- **THEN** snapshot Git commands receive no ownership exception and retain Git's ordinary ownership check
