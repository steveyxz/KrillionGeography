import "server-only";

import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { unstable_cache } from "next/cache";
import {
  rarityCategories,
  rarityPointsByIndex,
  type Answer,
  type Prompt,
} from "@/lib/sets";

const resourcesDirectory = path.join(process.cwd(), "resources");

type StoredPrompt = {
  question: string;
  answers: Record<string, number>;
};

function isRarityIndex(value: unknown): value is 0 | 1 | 2 | 3 | 4 {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value < rarityCategories.length
  );
}

function parseQuestionSet(value: unknown, source: string): Prompt[] {
  if (!Array.isArray(value) || value.length !== 7) {
    throw new Error(`${source} must contain exactly 7 questions`);
  }

  return value.map((prompt, promptIndex) => {
    if (
      !prompt ||
      typeof prompt !== "object" ||
      typeof (prompt as Prompt).question !== "string" ||
      typeof (prompt as Prompt).answers !== "object" ||
      (prompt as Prompt).answers === null ||
      Array.isArray((prompt as Prompt).answers) ||
      Object.keys((prompt as Prompt).answers).length === 0
    ) {
      throw new Error(
        `${source} has an invalid question at index ${promptIndex}`,
      );
    }

    const typedPrompt = prompt as StoredPrompt;
    const answers = Object.entries(typedPrompt.answers).map(
      ([label, rarity], answerIndex): Answer => {
        if (!label || !isRarityIndex(rarity)) {
          throw new Error(
            `${source} has an invalid answer at question ${promptIndex}, index ${answerIndex}`,
          );
        }
        const category = rarityCategories[rarity];
        return {
          label,
          category,
          points: rarityPointsByIndex[rarity],
        };
      },
    );

    return { question: typedPrompt.question, answers };
  });
}

async function readQuestionSet(id: string): Promise<Prompt[]> {
  if (!/^[A-Za-z0-9_-]+$/.test(id)) throw new Error("Invalid question-set id");
  const source = path.join(resourcesDirectory, `${id}.json`);
  const contents = await readFile(source, "utf8");
  return parseQuestionSet(JSON.parse(contents) as unknown, source);
}

export async function listQuestionSetIds() {
  const files = await readdir(resourcesDirectory);
  return files
    .map((file) => /^([A-Za-z0-9_-]+)\.json$/.exec(file)?.[1])
    .filter((id): id is string => Boolean(id));
}

export const getQuestionSet = unstable_cache(
  async (id: string) => readQuestionSet(id),
  ["question-set"],
  { revalidate: 60, tags: ["question-sets"] },
);

export function serializeQuestionSet(questionSet: Prompt[]): StoredPrompt[] {
  return questionSet.map((prompt) => ({
    question: prompt.question,
    answers: Object.fromEntries(
      prompt.answers.map((answer) => [
        answer.label,
        rarityCategories.indexOf(answer.category),
      ]),
    ),
  }));
}

export { parseQuestionSet };
