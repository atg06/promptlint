# Security Policy

## Supported versions

Security fixes are released for the latest minor version of promptlint.

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a vulnerability

Please do not open a public issue for security problems.

Report vulnerabilities privately through GitHub's private vulnerability reporting: open the **Security** tab of this repository and choose **Report a vulnerability**. If that is not available, contact the maintainer through https://github.com/atg06.

Include as much of the following as you can:

- The promptlint version and the Python version you used
- A minimal input file or command that reproduces the problem
- The impact you expect, such as code execution, path traversal, or denial of service

We aim to acknowledge reports within 7 days and will keep you informed while we investigate. Once a fix is available, we will publish a security advisory and credit the reporter unless they prefer to remain anonymous.

## Scope notes

promptlint reads files and never makes network requests. Reports about how it parses untrusted prompt files, configuration files, or templates are in scope.
