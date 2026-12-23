import assert from "node:assert/strict";
import { test } from "node:test";
import { LEVELS, levelOf } from "./levels.ts";

const st = (status: "locked" | "active" | "introduced" | "mastered" | "review", n: number, confidence: number, reviewsPassed = 0) =>
  ({ status, n, confidence, reviewsPassed });

test("a skill with no attempts is untested, whatever its status", () => {
  assert.equal(levelOf("locked", null).name, "untested");
  assert.equal(levelOf("active", st("active", 0, 0)).name, "untested");
});

test("a skill in practice is learning below confidence 0.5 and practiced from there", () => {
  assert.equal(levelOf("active", st("active", 3, 0.3)).name, "learning");
  assert.deepEqual(levelOf("active", st("active", 6, 0.5)), { name: "practiced", rank: 2, note: "in practice" });
  assert.equal(levelOf("active", st("active", 8, 0.85)).note, "close to mastered");
});

test("a mastered skill climbs one level for every two reviews passed, with the review interval", () => {
  const got = [0, 1, 2, 3, 4, 5, 6, 9].map((r) => levelOf("mastered", st("mastered", 8, 1, r)));
  assert.deepEqual(got.map((l) => l.name), ["solid", "solid", "fluent", "fluent", "automatic", "automatic", "second nature", "second nature"]);
  assert.deepEqual(got.map((l) => l.note), [1, 2, 4, 8, 16, 32, 60, 60].map((d) => `reviewed every ${d} day${d === 1 ? "" : "s"}`));
  assert.equal(got[7].rank, LEVELS.length - 1);
});

test("a skill due for review keeps its level and says so", () => {
  assert.deepEqual(levelOf("review", st("review", 12, 1, 2)), { name: "fluent", rank: 4, note: "review due now" });
});

test("mastered in another language only starts at solid", () => {
  assert.equal(levelOf("mastered", null).name, "solid");
  assert.equal(levelOf("mastered", st("locked", 0, 0, 0)).name, "solid");
});
