# Security Policy

Afterdeck runs on your Mac and can control parts of it, so security reports are very welcome.

## Supported versions

Only the latest version on `main` gets security fixes.

## Reporting a vulnerability

**Please don't report vulnerabilities in public issues.** Use GitHub's private reporting instead:
**Security › Report a vulnerability** on this repository.

Include what an attacker needs (for example: on the same Wi-Fi, holding the token, or a website the user visits),
the steps to reproduce, and what they can do afterwards. You should hear back within a few days.

## What's in scope

The threat model and the protections already in place are described in the guide's [Security](docs/guide.md#security)
section. Reports that show a way around any of them are especially useful, for example:

- reaching the API, or the Mac's local services, without the token
- running commands or scripts on the Mac through the iPad
- reading or injecting traffic between the iPad and the Mac
