import assert from "node:assert/strict";
import test from "node:test";
import { clearSavedStudentData } from "../src/services/studentData.js";

test("clears onboarding, roadmap history, and progress but preserves market data and theme", () => {
  const values = new Map([
    ["careerpath-ai:onboarding", "profile"],
    ["careerpath-ai:roadmap-history", "history"],
    ["careerpath-ai:roadmap-progress", "progress"],
    ["careerpath-ai:theme", "dark"],
    ["careerpath-ai:market-cache", "market"],
  ]);
  globalThis.window = {
    localStorage: {
      removeItem(key) {
        values.delete(key);
      },
    },
  };

  clearSavedStudentData();

  assert.deepEqual([...values.keys()], [
    "careerpath-ai:theme",
    "careerpath-ai:market-cache",
  ]);
  delete globalThis.window;
});

test("surfaces browser storage failures instead of reporting a successful reset", () => {
  globalThis.window = {
    localStorage: {
      removeItem() {
        throw new Error("storage blocked");
      },
    },
  };

  assert.throws(clearSavedStudentData, /storage blocked/);
  delete globalThis.window;
});
