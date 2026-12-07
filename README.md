# aws-route53-manager

[![CI](https://github.com/guydalziel/aws-route53-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/guydalziel/aws-route53-manager/actions/workflows/ci.yml)
[![CodeQL](https://github.com/guydalziel/aws-route53-manager/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/guydalziel/aws-route53-manager/security/code-scanning)
[![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue)](pyproject.toml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)

`aws-route53-manager` is a small command-line utility to simplify creating, updating, and deleting Route 53 DNS records.

It currently supports single-record changes for `A`, `AAAA`, and `CNAME` records and uses your normal AWS
credentials from the boto3 credential chain.

The implementation lives under `aws_route53_manager/` and is exposed both as an installed console command and as
`python -m aws_route53_manager`.

## What It Does

- Validates and normalises every input before making an AWS call, and refuses anything Route 53 would reject.
- Lists hosted zones in the current AWS account and chooses the longest matching zone name.
- Submits a single `CREATE`, `DELETE`, or `UPSERT` change request to Route 53.
- Exits with a non-zero status if validation, malformed AWS responses, or AWS operations fail.

## Requirements

- Python 3.14 or newer
- An AWS identity with Route 53 permissions

Runtime dependencies (`boto3`, `loguru`) are declared in `pyproject.toml` and installed automatically.

Install the package with:

```bash
python3 -m pip install .
```

For development, install [Hatch](https://hatch.pypa.io/) and use the project scripts:

```bash
hatch run lint   # ruff check, ruff format --check, mypy --strict
hatch run test   # pytest
hatch build      # sdist and wheel into dist/
```

See [BUILD.md](BUILD.md) for the full build and release workflow and [CONTRIBUTING.md](CONTRIBUTING.md) for
contribution guidelines.

## License

This project is licensed under the GNU General Public License, version 3 or any later version (`GPL-3.0-or-later`).
See [LICENSE](LICENSE).

## Versioning

Versions come from Git tags through `hatch-vcs`.

- Releases are tagged `vX.Y.Z`; building from that tag resolves to `X.Y.Z`.
- Building from later commits resolves to a development version such as `X.Y.(Z+1).devN+g<hash>`.
- Pushing a `v*` tag triggers the release workflow, which builds the distributions and attaches them to a GitHub release.

## AWS Permissions

The tool needs permission to:

- `route53:ListHostedZonesByName`
- `route53:ChangeResourceRecordSets`

It uses the standard boto3 credential chain, so `AWS_PROFILE`, environment variables, IAM roles, and shared config files all work.
Credentials are never printed or logged, and log output never includes local variable dumps.

## Usage

After installation, the package exposes the `aws-route53-manager` console script. You can also run it directly from a
checkout with `python -m aws_route53_manager`.

```text
aws-route53-manager [-h] [--version] [--action {CREATE,DELETE,UPSERT}] [--ttl TTL]
                    [--record-type {A,AAAA,CNAME}]
                    [--log-level {TRACE,DEBUG,INFO,SUCCESS,WARNING,ERROR,CRITICAL}]
                    [--log-timestamps]
                    record value
```

### Options

```text
positional arguments:
  record                Fully-qualified record name, e.g., app.example.com.
  value                 Record value: IPv4 address for A records, IPv6 address for AAAA
                        records, DNS name for CNAME records.

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
  --action {CREATE,DELETE,UPSERT}
                        Change action to submit, default: CREATE.
  --ttl TTL             DNS record TTL in seconds, default: 300.
  --record-type {A,AAAA,CNAME}, --type {A,AAAA,CNAME}
                        DNS record type, default: A.
  --log-level {TRACE,DEBUG,INFO,SUCCESS,WARNING,ERROR,CRITICAL}
                        Console log verbosity, default: INFO.
  --log-timestamps      Include timestamps in console log output.
```

### Exit codes

| Code | Meaning                                                      |
|------|--------------------------------------------------------------|
| 0    | Route 53 accepted the change.                                |
| 1    | AWS rejected the change, or returned an unexpected response. |
| 2    | Invalid command-line input; nothing was sent to AWS.         |
| 130  | Interrupted with Ctrl-C.                                     |

## Examples

Create an `A` record:

```bash
aws-route53-manager app.example.com 203.0.113.10
```

Create an `AAAA` record:

```bash
aws-route53-manager ipv6.example.com 2001:db8::10 --record-type AAAA
```

Upsert a `CNAME` record:

```bash
aws-route53-manager api.example.com lb-123456.eu-west-1.elb.amazonaws.com --record-type CNAME --action UPSERT
```

Create an ACM validation record:

```bash
aws-route53-manager _abcde.example.com _token.acm-validations.aws --record-type CNAME --action UPSERT
```

Create a wildcard record:

```bash
aws-route53-manager '*.example.com' 203.0.113.20
```

Delete a record:

```bash
aws-route53-manager old.example.com 203.0.113.10 --action DELETE
```

Route 53 only deletes a record when the type, value, and TTL all match the existing record exactly, so pass the
record's current `--ttl` if it is not 300.

## How Hosted Zone Selection Works

The tool does not require a hosted zone ID. It lists the hosted zones in your account and picks the most specific
matching zone name.

For example, if your account contains both `example.com` and `dev.example.com`, then:

- `api.example.com` uses the `example.com` zone
- `api.dev.example.com` uses the `dev.example.com` zone

This makes the tool safer for accounts that use delegated subdomains.

When a public and a private hosted zone share the same name, the public zone is used. If two zones with the same
name are both public or both private, the tool refuses the change rather than guessing.

## Input Validation

- Record names are normalised to lowercase and a single trailing `.` is removed.
- Labels may contain ASCII letters, digits, `-` and `_`; a wildcard `*` is allowed only as the first label.
- The top-level label cannot be numeric, which catches swapped `record` and `value` arguments.
- `A` values must be valid IPv4 addresses; `AAAA` values must be valid IPv6 addresses without a scope identifier.
- `CNAME` values are validated as fully-qualified, non-wildcard DNS names.
- TTL must be an integer between `0` and `2147483647`.
- Invalid AWS SDK response shapes raise explicit errors instead of being silently ignored.

## Security

See [SECURITY.md](SECURITY.md) for the vulnerability reporting process.
