// On-device model catalog. Every entry is the exact GGUF file benchmarked in
// docs/research/on-device-models.md (same URL, size and SHA-256), so what runs
// on the phone is what was measured on the desktop.

export type ModelSpec = {
  id: string;
  name: string;
  url: string;
  file: string;
  bytes: number;
  sha256: string;
  license: string; // model weights licence, shown on the Credits screen
  note: string;
};

export const MODELS: ModelSpec[] = [
  {
    id: 'granite-4-h-micro-q4km',
    name: 'Granite 4.0 H Micro (Q4_K_M)',
    url: 'https://huggingface.co/lmstudio-community/granite-4.0-h-micro-GGUF/resolve/main/granite-4.0-h-micro-Q4_K_M.gguf',
    file: 'granite-4.0-h-micro-Q4_K_M.gguf',
    bytes: 1942564064,
    sha256: '2516a6a994787105565319ea6d2c4558e64e7f60339ece97fcf12fc292613529',
    license: 'Apache 2.0 (IBM)',
    note: 'Judged 48/63. Best size/score; European languages. Weak Japanese.',
  },
  {
    id: 'qwen3.5-4b-q4km',
    name: 'Qwen3.5 4B (Q4_K_M)',
    url: 'https://huggingface.co/lmstudio-community/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf',
    file: 'Qwen3.5-4B-Q4_K_M.gguf',
    bytes: 2707513696,
    sha256: '25082a7dd3776cc3c741c6347d3bd04523f05796607b3fbc32fa3a25dfa1418c',
    license: 'Apache 2.0 (Alibaba Qwen)',
    note: 'Judged 47/63. Fluent, but explanations often wrong.',
  },
];

export const DEFAULT_MODEL = MODELS[0];

/** Anything the app downloads once and verifies by size (models, language packs). */
export type Download = {url: string; file: string; bytes: number; sha256: string};

/** Language packs (docs/content/PACKS.md), published as GitHub release assets. */
export const PACKS: (Download & {lang: string; name: string})[] = [
  {
    lang: 'de',
    name: 'German pack v1',
    url: 'https://github.com/albertoHdzE/iBeto/releases/download/pack-de-v1/de.pack.sqlite',
    file: 'de.pack.sqlite',
    bytes: 157655040,
    sha256: '0f428e88e83b61387a77675d6ebb14744fd3bf85f5894436d7713f040594db2f',
  },
];
export const DEFAULT_PACK = PACKS[0];
