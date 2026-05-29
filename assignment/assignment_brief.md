# Software Requirements Specification (SRS)

## 1. Introduction

### (a) Purpose
The purpose of this document is to define the formal technical specifications (the "how")
for the GitHub Activity Tracker tool built by Contract Hub for Advanced Medical Devices. This system will fetch contribution data from GitHub repositories, analyze commit
activity, and determine the most active contributors.

### (b) Scope
This tool will analyze GitHub repositories to determine the most active contributor based
on predefined metrics. The tool will be designed to support multiple repositories and
provide clear and accurate results. The system will be used by engineering managers and
team leads.

### (c) Intended Audience
- Engineering teams at Contract Hub, responsible for development.
- QA/Test teams, ensuring that the system meets functional and performance requirements.

### (d) References
i. GitHub REST API Documentation
ii. OAuth Authentication Guide

## 2. System Overview

The GitHub Activity Tracker is a standalone tool designed to integrate with the GitHub API. It
will be used by Advanced Medical Devices (AMD) to analyze commit history, rank contributors, and generate reports. The system does not modify repository contents but reads contribution data.

**System Functions**

The system will:
- Authenticate with GitHub API using OAuth.
- Retrieve commit history from specified repositories.
- Process commit data to determine the most active contributor.
- Provide ranking and filtering options based on time periods.
- Export contributor rankings in JSON format.

**User Characteristics**

The primary users are:
- Engineering Managers - View reports on the most active contributors.
- Team Leads - Track and analyze team contributions.
- Software Engineers - Check their own rankings and contribution levels.
- IT Administrators - Manage authentication, security, and API access.

**Constraints**
- The system must use the GitHub REST API.
- API requests are subject to GitHub's rate limits.
- Authentication must be handled via OAuth tokens.
- The system must return results within 5 seconds.

**Assumptions and Dependencies**
- The repository must exist and be accessible to the user.
- Users must have the necessary permissions to retrieve commit history.
- The system depends on the availability of the GitHub API.

## 3. Functional Requirements

FR-01 (Medium) The system shall allow users to authenticate via the GitHub API by specifying
a credentials file on the command line (map: URS-01).

TODO


## 4. Interfaces

### (a) API Interfaces
- The system will interact with GitHub's REST API to fetch commit and contributor
data.
- Authentication will be handled via OAuth tokens.
- API endpoints include:
  - GET /repos/owner/repo/contributors
  - GET /repos/owner/repo/commits
  - GET /users/username/events/public

### (b) User Interface (UI)
- A command line interface for displaying ranked contributors.
- Filters for time-based contribution rankings.
- Export options for downloading JSON reports.

## 5. Data Requirements

### (a) Collected Data
- Contributor name, GitHub username
- Number of commits

### (b) Stored Data
- Temporary caching of contributor rankings
- User authentication tokens (secure storage)

## 6. System Architecture

### (a) Architecture Overview
- The system follows a client-server architecture where the server is GitHub.

### (b) Main Components
- UI: A command line UI using Python 3.12 standard libraries.
- Cache (Optional): A temporary cache for API responses.
- Authentication Module: OAuth authentication for secure API access.

## 7. Failure Handling

### (a) Error Handling
- Graceful degradation in case of API failures (retry mechanisms, user notifications).
- Handling private repository access errors.
- Validation of user inputs (e.g., invalid repository names).

### (b) API Rate Limits
- Implement exponential backoff for API requests.
- Cache recent results to reduce API calls.

## 8. Performance Benchmarks

### (a) Expected Response Times
- The system shall process API data within five seconds under normal conditions.
- Fetching and ranking contributors shall not exceed 3 seconds for repositories with
fewer than 10,000 commits.

### (b) Scalability Requirements
- The system must handle concurrent requests from multiple users.
- The system should scale to support thousands of repositories.

### (c) Load Handling
- Use load balancing for handling multiple concurrent API requests.
- Implement caching layers to minimize redundant API calls.

## 9. System Tests

T1 Scenario: Valid repository with multiple contributors
Expectation: Correct ranking of contributors displayed.

T2 Scenario: Valid repository with no contributors
Expectation: Error message: No contributions found.

T3 Scenario: Attempt to authenticate using a GitHub account
Expectation: System successfully authenticates and grant access.

TODO

## 10. Non-Functional Requirements

### (a) Scalability Requirements:
The system shall support simultaneous access by thousands of engineers without performance degradation.
The system shall be designed to handle multiple concurrent API requests efficiently using
caching and rate-limiting mechanisms.
The system shall scale horizontally by distributing API requests and processing workloads
across multiple instances if necessary.

### (b) Performance Requirements:
The system shall process API data and return results within five seconds under normal
operating conditions.
The system shall fetch and rank contributors within three seconds for repositories with
fewer than 10,000 commits.
The system shall optimize API calls by implementing caching and batching mechanisms
where applicable.
The system shall include logging and monitoring tools to detect and resolve performance
bottlenecks.

### (c) Usability Requirements:
The system shall provide a user-friendly command-line interface (CLI) with clear instructions and minimal configuration steps.
The system shall allow users to filter contributor rankings by specific time periods (e.g.,
last week, last month, last year).
The system shall present error messages with meaningful descriptions and possible resolutions to guide users.
The system shall support exporting contributor rankings in JSON format for integration
with external analytics and reporting tools.
The system shall provide detailed usage documentation for engineers, team leads, and IT
administrators.

### (d) Security Requirements:
The system shall use OAuth authentication for secure access to the GitHub API and shall
not store user credentials in plain text.
The system shall encrypt all stored authentication tokens using industry-standard encryption techniques such as AES-256.
The system shall ensure all data transmissions occur over a secure channel using TLS 1.2
or higher.
The system shall log authentication attempts and API access activities for auditing and
security monitoring.
The system shall implement rate limiting and request throttling mechanisms to prevent
API abuse.
The system shall follow the principle of least privilege, ensuring that users can only access
data relevant to their role.

## 11. Traceability Matrix

- URS: URS-01 Support authentication and authorization via GitHub API
  SRS: FR-01 System shall allow users to authenticate via GitHub API
  verification: System Test (T3)
- URS: URS-08: Process API data within five seconds
  SRS: Non-Functional Requirement: Performance
  verification: System Test (Performance Benchmark)
TODO

- URS: URS-09: Securely store authentication tokens
  Non-Functional Requirement: Security
  verification: Security Audit

## 12. Changelog

2025-02-25 — Created by (Contract Hub Engineering Team)
2025-02-26 — Signed off by (Contract Hub Customer Team lead)