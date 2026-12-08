# Metrics

Published points are complete UTC hours. An hour is included only when both of these are true: every block in the hour is inside the public node's retained `eth_getLogs` window, and the chain head is at least 1,200 blocks past the end of the hour. The open hour is excluded. A full UTC day is not claimed unless every hour of that day was collected this way.

| Metric | Definition |
| --- | --- |
| Router transactions | Distinct `transaction_hash` values with the measured aggregator event. One transaction that emits the event twice counts once. |
| Events | Distinct `transaction_hash + log_index` values for that event. |
| Transaction senders | Distinct `transaction.from` values. Senders are not summed across hours or chains. The window figure is the size of the union. |
| Tracked chains | Chains with a high-confidence rule in the headline. V0.1 has one. |
| Verified contracts | High-confidence contracts included in the headline. V0.1 has one. |
| Change | `(current - previous) / previous` for the latest complete hour against the previous complete hour. If that hour is missing or its total is zero, the change is `N/A`. |
| 7-hour average | Mean of router transactions over seven consecutive complete UTC hours. A gap makes the average null. |

USD volume is not published. Share among tracked services is not published, because only one service is measured. A one-chain share is not shown.

Missing hours stay null. They are not filled with zero. A collected hour with no events is a real zero only after the activity canary still returns logs for that block range.
