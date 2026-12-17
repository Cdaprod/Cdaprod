# Batch branding synchronization

Baseline (owner-verified): 892 repositories, 404 forks, 488 eligible (307 public, 181 private). Counts are not hardcoded.

Install the GitHub App on all repositories. Set HANDOFF_APP_ID and HANDOFF_PRIVATE_KEY in Actions variables and secrets respectively. The manual workflow runs tests and produces a read-only manifest using an installation token. Compare inventory counts with the authenticated owner inventory; a limited installation cannot discover repositories outside its scope.

Review each proposed repository for upstream provenance, including detached copies, and inspect the existing README before approving it. GitHub fork metadata alone cannot establish authorship. Missing README, ambiguous branding and front matter are held. Existing managed branding is preserved. The canonical SVG URLs are shared across repositories.

Local preview with a short-lived installation token in GH_TOKEN:

    python scripts/sync-branding.py --manifest branding-manifest.json

After reviewing the manifest, use a write-capable installation token and explicitly approve repository names:

    python scripts/sync-branding.py --apply --manifest branding-manifest.json --digest REVIEWED_SHA256 --approved Cdaprod/example

The digest binds the reviewed manifest; README blob SHA and proposed content digest are checked before writing. Protected branches fail rather than bypass protection. Apply is not transactional across repositories: retain commit receipts and regenerate the manifest after partial failures. No automated apply workflow is enabled. Keep manifests private because they contain private repository names.
