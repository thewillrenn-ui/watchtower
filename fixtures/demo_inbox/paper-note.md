# Reading note — prompt injection in the wild

The EchoLeak case (CVE-2025-32711) is the one to remember: a single crafted
email made Microsoft 365 Copilot leak internal files, with zero clicks from
the user. Indirect prompt injection is the default threat model for anything
that reads the outside world and then acts.

Why this matters for Watchtower: the agent reads feeds, papers and inbox
files every run. Every one of those is untrusted input until the firewall
says otherwise.
