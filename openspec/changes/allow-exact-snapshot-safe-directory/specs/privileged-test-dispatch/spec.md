## ADDED Requirements

### Requirement: Exact Git ownership exception for snapshot capture
The dispatcher SHALL honor only an effective, literal `safe.directory` entry in the service account's normal global Git configuration that exactly matches the canonical operator-configured repository path. Snapshot Git commands SHALL remain isolated from all other global or system settings and caller-provided Git environment overrides.

#### Scenario: Evaluate effective entries across global inputs
- **WHEN** both standard global root files are confirmed readable or genuinely absent and Git's combined lookup succeeds
- **THEN** only entries after the last empty reset in Git's returned value stream are effective
- **AND** a nested include omitted by Git without a reported failure contributes no entries and does not independently invalidate the lookup

#### Scenario: Operator explicitly trusts the selected checkout
- **WHEN** Git would otherwise refuse the selected checkout solely because of ownership and its exact canonical path is effective under the lookup rule above
- **THEN** snapshot Git commands can access that checkout subject to ordinary permissions and snapshot validation
- **AND** export still uses the staged contents without executing hooks or filters

#### Scenario: No effective exact approval
- **WHEN** either root check or the combined lookup fails, or the exact entry is missing or cleared in Git's result, including when only a wildcard, directory-wide pattern, noncanonical alias or non-global entry matches
- **THEN** snapshot Git commands receive no ownership exception and retain Git's ordinary ownership check
