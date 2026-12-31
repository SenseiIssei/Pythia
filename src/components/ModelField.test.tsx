import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import type { LlmProviderInfo } from "../types";
import { ModelField } from "./ModelField";

vi.mock("../ai", () => ({ aiMode: () => "native", aiModels: async () => [] }));

const own: LlmProviderInfo = { id: "custom", label: "Own server", defaultModel: "", suggestedModels: [], envKey: "", needsKey: false, configured: true, local: true };
const html = (p: Partial<LlmProviderInfo>) => renderToStaticMarkup(<ModelField provider={{ ...own, ...p }} value="" onChange={() => {}} />);

it("offers the names it knows and the list of the provider itself", () => {
  const s = html({ defaultModel: "big", suggestedModels: ["big", "small"] });
  expect(s).toContain('placeholder="big"');
  expect(s).toContain('<option value="small"');
  expect(s).toContain("Load all models");
});

it("asks for a name where there is no default, and for no list without a key", () => {
  expect(html({})).toContain("Name of the model");
  expect(html({ configured: false })).not.toContain("Load all models");
});
