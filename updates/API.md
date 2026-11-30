# Shared update API (Gpw.Updates, .NET Framework 4.8)

All paths passed by the UI are absolute. `root` is the existing stable installation root, never a version directory. `UpdateSettings.Channel` defaults to `stable`, independently of the installed preview's channel. `UpdateDefaults` now pins public GitHub repository `Auth3r/TFD-offline` and publisher `auth3r-tfd-release-20261201`'s RSA3072 public key. No user token, cookie, password or publishing private key is used by the client. An empty or inaccessible release list does not disable the installed application.

```csharp
var settings = UpdateSettings.Load(root);
var client = new UpdateClient(root, settings);
UpdateManifest release = await client.CheckAsync(settings.Channel, progress, cancellation);
VerifiedUpdate downloaded = await client.DownloadAsync(release, progress, cancellation);
VerifiedUpdate imported = await client.ImportLocalAsync(zipPath, progress, cancellation);
string plan = UpdateInstaller.PrepareHandoff(root, downloaded, Process.GetCurrentProcess().Id, true);
UpdateInstaller.StartUpdater(root, plan); // UI exits only after successful handoff.
// Normal frontend startup, before launching any Python/game:
if (UpdateInstaller.NeedsRecovery(root)) {
    var recovery = UpdateInstaller.PrepareRecoveryHandoff(root, Process.GetCurrentProcess().Id, true);
    UpdateInstaller.StartUpdater(root, recovery);
    return; // Exit this frontend; worker waits for its exact identity to exit.
}
// Only an independent worker/core fixture may recover in-process:
UpdateInstaller.RecoverBeforeLaunch(root, progress);
string rollbackPlan = UpdateInstaller.PrepareRollbackHandoff(root, Process.GetCurrentProcess().Id, true);
UpdateInstaller.StartUpdater(root, rollbackPlan); // Same wait/reopen path; programs only.
```

`progress` is `IProgress<UpdateProgress>` and `cancellation` is `CancellationToken`. Progress properties: `State`, `Message`, `Percent` (-1 for indeterminate), `BytesReceived`, `TotalBytes`. States include `Checking`, `Downloading`, `Verifying`, `Staging`, `Waiting`, `Installing`, `Recovering`, `Completed`, `Failed`. A successful HTTP request is never an installed update. Exceptions carry a plain reason; network failure does not disable the installed application.

`UpdateManifest` display properties: `Version`, `Build`, `Channel`, `SteamBuild` (empty means not registered), `ClientVersion`, `ClientSha256`, `Notes`, `TestFocus`, `KnownIssues`, `RequiredUpdaterVersion`, `MinimumDataSchema`, `MaximumDataSchema`, `PackageUrl`, `PackageSize`, `PackageSha256`, `Files`. `VerifiedUpdate` has `Manifest`, `Directory`, `PackagePath`, `EnvelopePath`. Installation re-verifies the signed envelope and package; mutating a display object cannot authorize files.

Trusted local configuration: `config/update.local.xml`, root `UpdateSettings`; `Channel`, `AutoCheck` (default false), `GitHubRepository` (`owner/repository`), optional `StableManifestUrl`/`TestManifestUrl` overrides, `AllowLoopbackHttpForFixture` (default false), and `TrustedKeys/Key` with `id` attribute and an escaped RSA public `RSAKeyValue` XML body. Empty URL overrides use GitHub's releases-list endpoint for the selected repository. Clearing both the repository and URL override explicitly disables online lookup. Additional local trusted keys are allowed; the same built-in key ID with a different modulus/exponent is refused on both load and save. No public key is accepted from a package, and private-key XML is refused. `UpdateSettings.Save(root)` writes only this explicitly selected update configuration. `ManifestUrl(channel)` resolves the actual source without installing anything.

GitHub discovery calls `https://api.github.com/repos/{owner}/{repo}/releases?per_page=100&page=N` anonymously. Stable excludes drafts and prereleases. Test excludes drafts and may select a preview, falling back to a stable release if it is newer/alone. Candidates are ordered by published time, with ID as a tie-breaker. A complete bounded list is required; exceeding the query budget reports an incomplete check rather than inventing a latest result. Each eligible program release contains exactly one `update-index.json` and one `program-update.zip`. A release without an index is skipped; ambiguous assets or a broken newest program release fail visibly rather than silently installing an older release.

The signed index version must match tag `v{Version}`. Its channel must match GitHub's prerelease flag (`test`/`stable`). Package URL and size must match the uploaded `program-update.zip` in that same repository/release; GitHub's optional digest must agree if present. GitHub JSON and its SHA digest do not replace publisher RSA verification. Online index, whole ZIP and embedded signed program manifest still pass the same existing verification chain.

Only GitHub browser-asset downloads may follow redirects. Every hop is manually checked, HTTPS/443 only, with no credentials/cookies: the exact original github.com asset path or exact host `release-assets.githubusercontent.com` under `/github-production-release-asset/`. No wildcard subdomain or arbitrary HTTPS/HTTP redirect is accepted; custom direct index sources still refuse redirects. The CDN host/path was observed with an anonymous HEAD of the official cli/cli release checksum asset and is documented by GitHub. A private internal loopback base is used only by explicit controlled fixtures and is not serialized into production settings.

Wire envelope JSON: `schema=tfd.signed-update.v1`, `key_id`, `payload` (base64 exact UTF-8 manifest bytes), `signature` (base64 RSA PKCS#1 SHA256 signature of those exact bytes). Inside each ZIP, mandatory `update.manifest.json` is this envelope with payload schema `tfd.program-update.v1`. It signs release metadata and every program file's `path`, `size`, `sha256`, `previous_sha256` (accepted installed hashes), `allow_missing`; it does not contain the ZIP's own hash. All other entries are those exact declared relative file paths; no wrapper root or extras. The user selects only this one ZIP. Ordinary cloud sharing links are downloaded manually and then imported.

The separately signed HTTPS feed payload uses `tfd.update-index.v1`: release display metadata plus `package_url`, `package_size`, `package_sha256`, `release_manifest_sha256`. The last hash binds the embedded signed envelope bytes. Online download verifies this outer index/whole ZIP, then uses exactly the local import signature/file verification and staging path. Thus no self-referential ZIP hash is required. Compatibility is the exact declaration `data_compatibility=tfd773919-schema23`, `requires_migration=false`, schema range exactly23; unknown or migration-requiring releases are refused. UI aliases `ClientRevision`, `SupportedBuild`, `DataCompatibility`, `MinUpdaterVersion` are available.

Full program payloads update declared application/backend/adapter/updater files. Existing Python runtime and all personal `config/data/logs/cache` trees are outside v1 payload scope. The only SQLite program asset allowed is the exact read-only content-catalog location. Files are staged first, then replaced atomically under the same root with durable prepared recovery records and previous program backups. No database/schema migration or personal-data rollback is implemented. V1 requires data compatibility to include schema23 and the registered client digest.

`GetInstallBlockReason(root)` reports active exact installation runtime/launcher and configured game identities; it never terminates processes. Download/import remains available while blocked. The detached updater is copied into the owned handoff directory, waits for the exact parent PID + creation time + executable identity to exit, then waits for runtime/game activity to end. It shows actual status/progress, installs, and optionally reopens the same root's launcher. No process name matching or game shutdown is used. `RollbackPrevious(root, progress)` restores only the last completed program transaction and never restores data. Recovery is mandatory before app launch when an unfinished prepared transaction exists.

The previous UI round did not publish. The newly authorized publication lane is owned by root: it prepares a clean public repository/release and keeps the production private key outside source and packages. This module only supplies the public repository/verification anchor and anonymous read/download behavior. Fixtures use an unrelated synthetic signing key, controlled loopback HTTP, harmless processes and fresh folders only. Local import remains a single signed ZIP and does not depend on GitHub availability.

Primary contract references: [GitHub list releases](https://docs.github.com/en/rest/releases/releases#list-releases), [download a release asset](https://docs.github.com/en/rest/releases/assets#get-a-release-asset), [official release-download CDN domain](https://docs.github.com/en/actions/reference/runners/self-hosted-runners#accessible-domains-by-function).
