# Security Policy

## Supported versions

Only the latest tagged release receives security fixes.

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's private vulnerability reporting:

<https://github.com/guydalziel/aws-route53-manager/security/advisories/new>

You should receive an acknowledgement within seven days. Once a fix is available it will be released with a
GitHub Security Advisory crediting the reporter unless they prefer otherwise.

## Scope

This tool submits DNS changes to AWS Route 53 using the caller's own AWS credentials via the boto3 credential chain.
It never stores, prints, or transmits credentials itself. Reports about credential handling, input validation, and
dependency vulnerabilities are all in scope.
