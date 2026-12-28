// What stands in the small card on Home (IdeasCard.tsx): what is written down,
// and what one's own positions miss. It reads nothing from the net and looks
// for nothing; the page does.

import { Lightbulb, TriangleAlert } from "lucide-react";
import { List, ListRow } from "../design";
import { openPage } from "../navigate";
import { useStore } from "../store";
import { ago } from "../design/format";
import { overAt, total, useIdeaLog } from "./log";
import { ownNotes } from "./own";
import { RULE_NAME, coinName, scoreText } from "./words";

const NOBODY = () => undefined;

export function CardBody() {
  const { positions, hand } = useStore();
  const log = useIdeaLog();
  const now = Date.now();
  const last = log.open.filter((x) => !x.r && now < overAt(x)).sort((a, b) => b.at - a.at)[0];
  const [note, ...more] = ownNotes({ positions, hand, holdings: null, marketOf: NOBODY });
  const score = total(log);
  return (
    <List className="-my-2">
      {note && <ListRow icon={TriangleAlert} title={note.title} subtitle={more.length > 0 ? `${note.text} ${more.length} more like this.` : note.text} onClick={() => openPage("ideas")} />}
      <ListRow
        icon={Lightbulb}
        title={last ? `${coinName(last.m)}: ${RULE_NAME[last.rule]}` : "What stands out right now"}
        subtitle={
          <span className="whitespace-normal">
            {last && `Noted ${ago(last.at)}. `}
            {score ? scoreText(score) : "Facts found by fixed rules, with costs and what speaks against them. Not advice."}
          </span>
        }
        onClick={() => openPage("ideas")}
      />
    </List>
  );
}
