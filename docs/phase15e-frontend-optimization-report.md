# Phase 15E frontend optimization

## Implementation

- App and Layout defer private workspace routes and assistant content, retaining the public and account pages in the initial bundle. The initial experimental split of Documentation and Login caused observed layout shifts of 0.34 and 0.04 respectively and was reverted. Shared route loading reserves viewport space and errors offer a reload.
- ActivityContext shares global history between the badge and history page. Project-specific history retains its separate server scope. The polling service serializes requests, polls active jobs every two seconds and idle history every ten seconds, suspends in hidden tabs, and wakes on visibility, connectivity, submitted jobs or manual refresh. Identical results retain React state identity.
- API reads reject stale session responses and respect abort signals. Project, experiment, dataset and assistant requests cancel scope-specific reads. Foreground ML waits stop when their workspace unmounts, retain submission identities and leave accepted background work recoverable through Activity.
- The responsive navigation breakpoint is aligned with the Activity link. The assistant preserves focus when closed. Prediction tables have keyboard-focusable labeled scroll regions and table headers. Evaluation charts stay contained during responsive resizing. The active-job label includes its visible text and count. The static SVG favicon uses the existing PipelineX brand.
- Production browser tests exercise real backend and MongoDB fixtures, saved artifact checks, accessibility scans and five viewport widths. The only added dependency is development-only @axe-core/playwright 4.14.1 (and its axe-core dependency).

## Measurement and limitations

The before and after browser runs use a fresh isolated production build, Chromium Edge, disabled cache and the same three-repetition public-route measurement. The static bundle analysis includes every emitted asset. The resource timing payload excludes the navigation document and cross-origin API bytes. The observed long-task blocking estimate is bounded to the measurement window. No Lighthouse score, throttled mobile performance, warm-cache performance or component render-duration comparison was measured.

The backend, model algorithms, training partitions, feature lineage, evaluation and persisted artifact contracts have no implementation changes in this milestone. The backend regression suite was run against an isolated database. The 15D benchmark findings and outstanding release risks remain in the project risk register.

Use the [baseline](phase15e-frontend-baseline.md) and [verification](phase15e-verification.md) for the raw measurements, comparison and reproduction.
