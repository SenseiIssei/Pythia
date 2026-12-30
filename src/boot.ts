// The language comes before everything else: many texts are read while the pages load, not when they show.
import { loadLanguage, savedLanguage } from "./i18n/t";

void loadLanguage(savedLanguage()).then(() => import("./main"));
