import { z } from "zod";

export const origin = z
  .url({ protocol: /^https?$/ })
  .parse(import.meta.env.VITE_API_BASE_URL);
