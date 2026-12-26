# Phase 7G - Fresh Resource Recheck

## Scope and Restrictions

This report is a read-only resource assessment. No real-data experiment or pilot was executed. No 40-unit experiment was executed. No Python experiment worker was launched. No source code, protocol configuration, dataset, manifest, result, lock, or lifecycle record was modified. No process was terminated or modified.

**NO EXPERIMENT WAS EXECUTED.**

## Measurement Method

Windows physical-memory measurements were obtained from `Win32_OperatingSystem`:

- Total: `TotalVisibleMemorySize`
- Available: `FreePhysicalMemory`
- Used: `TotalVisibleMemorySize - FreePhysicalMemory`
- Memory usage: used divided by total

The primary values below use GiB (1 GiB = 1,073,741,824 bytes). As an independent consistency check, `Win32_PerfFormattedData_PerfOS_Memory.AvailableBytes` was also recorded. It agreed closely with the system-memory availability values.

## Repeated Memory Measurements - Fresh Recheck 2026-12-26

| Sample | Timestamp (local, UTC+06:00) | Total physical RAM | Available physical RAM | Used physical RAM | Memory usage | Available GiB |
|---|---|---:|---:|---:|---:|---:|
| Initial | 2026-12-26T00:27:38.911+06:00 | 7.856 GiB | 0.522 GiB | 7.334 GiB | 93.35% | 0.522 |
| After 60 seconds | 2026-12-26T00:28:39.505+06:00 | 7.856 GiB | 0.677 GiB | 7.179 GiB | 91.38% | 0.677 |
| After another 60 seconds | 2026-12-26T00:29:40.018+06:00 | 7.856 GiB | 0.568 GiB | 7.288 GiB | 92.77% | 0.568 |

The independent performance-counter available-memory values were 0.516 GiB, 0.677 GiB, and 0.558 GiB, respectively.

All three measurements were obtained. There are no missing samples.

## Largest Memory-Consuming Processes

The process working-set snapshot was taken after the third memory measurement.

| Process name | PID | Working set / memory usage |
|---|---:|---:|
| bdservicehost | 2860 | 573.41 MiB |
| chrome | 896 | 459.08 MiB |
| Code | 16680 | 363.70 MiB |
| chrome | 3632 | 299.55 MiB |
| Code | 17468 | 265.09 MiB |
| Code | 17404 | 217.09 MiB |
| Code | 6216 | 171.17 MiB |
| copilot-runtime | 18900 | 168.68 MiB |
| chrome | 16516 | 166.71 MiB |
| explorer | 7032 | 166.16 MiB |
| Code | 8532 | 153.34 MiB |
| PhoneExperienceHost | 1756 | 145.69 MiB |
| Code | 9368 | 140.22 MiB |
| chrome | 17184 | 120.15 MiB |
| SearchHost | 11404 | 117.87 MiB |

## Disk and CPU

- Project drive: `C:`
- Project path: `C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research`
- Free disk space: 77.659 GiB
- Project-drive size: 222.079 GiB
- CPU model: Intel(R) Core(TM) i3-8145U CPU @ 2.10GHz
- Logical processor count: 4

Disk capacity is not used as evidence for pilot readiness.

## Readiness Decision

Operational threshold: at least 2.0 GiB available RAM.

- Initial: 0.522 GiB, below threshold
- 60-second sample: 0.677 GiB, below threshold
- 120-second sample: 0.568 GiB, below threshold

**Verdict: `RESOURCE_THRESHOLD_NOT_MET`**

Any measurement below 2 GiB means the threshold is not met. The threshold is a conservative operational reserve, not proof of full-unit memory requirements.

## Another Recheck

Another recheck is appropriate if system memory conditions are expected to change materially or after the process/memory environment has been deliberately changed. In this fresh recheck, available memory ranged from 0.522 GiB to 0.677 GiB, with no sample at or above the 2 GiB threshold.

This report does not authorize or launch any pilot.
