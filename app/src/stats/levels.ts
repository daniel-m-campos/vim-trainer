// Named levels over the model's status and review count, for the stats screen.
//
//   levelOf("mastered", { ...st, reviewsPassed: 2 })  ->  { name: "fluent", rank: 4, note: "reviewed every 4 days" }
//
// The model stores no level: a skill is untested, in practice (learning, practiced) or
// mastered, and a mastered skill climbs one level for every two reviews it passes.

import { COMPOSITE_CONF, intervalDays } from "../model/model.ts";
import type { SkillState, Status } from "../model/model.ts";

export interface Level {
  name: string;
  /** 0 (untested) to 6 (second nature). */
  rank: number;
  /** What the level means for this skill now, e.g. "reviewed every 4 days". */
  note: string;
}

/** The level names in rank order, 0 first. */
export const LEVELS: readonly string[] = ["untested", "learning", "practiced", "solid", "fluent", "automatic", "second nature"];

/** Confidence at which a skill in practice reads as "practiced" rather than "learning". */
export const PRACTICED_CONF = 0.5;

const MASTERED_BASE = 3;
const REVIEWS_PER_LEVEL = 2;

/** The level of a skill from its status and state in one language (`st` null: never drilled there). */
export function levelOf(status: Status, st: Pick<SkillState, "status" | "n" | "confidence" | "reviewsPassed"> | null | undefined): Level {
  if (status === "mastered" || status === "review") {
    // Mastered in another language only: the reviews belong to that language, so start at the first mastered level.
    const own = st && (st.status === "mastered" || st.status === "review") ? st.reviewsPassed : 0;
    const rank = Math.min(MASTERED_BASE + Math.floor(own / REVIEWS_PER_LEVEL), LEVELS.length - 1);
    const days = intervalDays(own);
    const note = status === "review" ? "review due now" : `reviewed every ${days} day${days === 1 ? "" : "s"}`;
    return { name: LEVELS[rank], rank, note };
  }
  if (!st || st.n === 0) return { name: LEVELS[0], rank: 0, note: "no attempts yet" };
  if (st.confidence >= PRACTICED_CONF) return { name: LEVELS[2], rank: 2, note: st.confidence >= COMPOSITE_CONF ? "close to mastered" : "in practice" };
  return { name: LEVELS[1], rank: 1, note: "in practice" };
}
