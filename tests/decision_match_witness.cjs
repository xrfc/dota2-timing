"use strict";
const assert = require("node:assert/strict");
const outcomes = require("../src/dota_items/workflow/review_casebook_ui/match-outcomes.js");
const checks = require("../src/dota_items/workflow/review_casebook_ui/match-checks.js");
const review = require("../src/dota_items/workflow/review_casebook_ui/match-review.js");
const {valid, invalid, groups} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
for (const [p, a, o, expected] of valid) {
  const computed = outcomes.windows(p, a, o);
  assert.deepEqual(computed, o.windows);
  for (const [name, status] of Object.entries(expected))
    assert.equal(computed.at(-1).goals[name].status, status, name);
  checks.layer(o, p.item, "outcome", p, a);
}
for (const [p, a, o] of invalid) {
  // A recomputed conclusion cannot turn contradictory raw evidence into a valid witness.
  o.windows = outcomes.windows(p, a, o);
  assert.throws(() => checks.layer(o, p.item, "outcome", p, a), Error);
}
for (const rows of groups) {
  for (const [p, a, o] of rows) {
    checks.layer(p, p.item, "observation");
    checks.layer(a, p.item, "action", p);
    checks.layer(o, p.item, "outcome", p, a);
  }
  review.clips(rows);
}
assert.deepEqual(review.clips(groups[0]), review.clips(groups[1]));
const history = groups.at(-1);
history[2][0].state.seen = [];
assert.throws(() => review.clips(history), Error);
