# 004 · Pin the build separately from runtime dependencies

Accepted for v1.0.0

The isolated package build resolves its backend separately from the application lock. A version range could change the wheel without a lockfile diff. Pin the backend to the same release as the CI installer and pin workflow actions to published commits. Dependabot tracks Python and workflow dependencies.

CI installs the built wheel over the editable install and checks imports outside the checkout. This catches missing package modules that source-tree tests can miss. Updating the installer and backend together requires a deliberate review when either pin changes.
