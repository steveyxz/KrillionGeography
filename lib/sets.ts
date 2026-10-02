export type Answer = {
  label: string;
  category: RarityCategory;
  points: number;
};

export type RarityCategory =
  | "plankton"
  | "schooler"
  | "rare"
  | "deep pull"
  | "one in a krillion";

export const rarityCategories = [
  "plankton",
  "schooler",
  "rare",
  "deep pull",
  "one in a krillion",
] as const satisfies readonly RarityCategory[];

export type RarityIndex = 0 | 1 | 2 | 3 | 4;

export const rarityPoints: Record<RarityCategory, number> = {
  plankton: 10,
  schooler: 30,
  rare: 60,
  "deep pull": 85,
  "one in a krillion": 100,
};

export const rarityPointsByIndex = [10, 30, 60, 85, 100] as const;

export type Prompt = {
  question: string;
  answers: Answer[];
};
