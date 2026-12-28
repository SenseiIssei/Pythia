// One write-up, read when it is opened and let go when it is closed.

import { useEffect, useState } from "react";
import { studyText } from "../studyFiles";
import { LoadingRows } from "../pagekit";
import { Markdown } from "./Markdown";

export function StudyText({ name, onStudy }: { name: string; onStudy: (name: string) => void }) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let on = true;
    studyText(name).then(
      (t) => on && setText(t),
      (e) => on && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      on = false;
    };
  }, [name]);
  if (error)
    return (
      <p role="alert" className="text-sm text-down">
        {error} Close it and open it again.
      </p>
    );
  return text == null ? <LoadingRows rows={3} label="Loading the write-up" /> : <Markdown source={text} onStudy={onStudy} />;
}
