"use strict";

const review = require("../src/dota_items/workflow/review_casebook_ui/match-review.js");
const cases = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const answers = Object.fromEntries(
  Object.entries(cases).map(([key, rows]) => [key, review.clips(rows)])
);
process.stdout.write(JSON.stringify(answers));
