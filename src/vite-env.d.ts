/// <reference types="vite/client" />

/** The lab's studies, listed when the app is built (scripts/studies-plugin.ts). */
declare module "virtual:study-index" {
  const index: import("./studies").StudyIndex;
  export default index;
}
