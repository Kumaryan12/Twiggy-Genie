# Recommendation algorithm

Discovery first applies current profile, cart and explicit filters to each candidate. A historical match cannot become eligible through rank. Closed catalogue entries requested for inspection retain their ineligible status and sort after eligible entries. Explicit price and ETA sorts, literal queries and venue menus preserve the existing order.

The optional personalized score on an eligible item is

```text
45 × repeated dish affinity
+ 25 × restaurant affinity
+ 20 × cuisine affinity
+ 10 × price affinity
```

Each observed order gets integer weight `100 - i` for zero-based recency index `i`. For dish, restaurant and cuisine, sum the qualifying order weights and scale down to an integer percentage of all eligible history weight. Quantity does not multiply a purchase observation. Price affinity is the floor of `100 × min(P, M) / max(P, M)`, where `P` is the current candidate unit price and `M` is median historical line unit price. These hand-set weights describe the initial algorithm. They were not learned from customer data.

The highest score wins. Existing restaurant rating, dish rating and stable catalogue IDs break ties. The winning eligible dish per restaurant remains the search response shape. Ordering and filtering happen before pagination. Zero or one delivered order falls back to regular ranking. No history explanation is shown until at least two purchases support the dish or cuisine claim. The summary includes historical price range, median total and typical quantity. Historical spice is descriptive only and does not override a current spice limit.

If there is insufficient evidence to resolve a requested “usual,” Genie asks which dish the user means. The ranked view can still recommend options using the current policy. Opting out makes the preferences query return an empty summary and skips the history join.
