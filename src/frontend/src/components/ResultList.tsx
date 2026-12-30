import type { SearchResult, TalkItem } from "../api";

export type View =
  | { kind: "random"; nothings: string[] }
  | { kind: "category"; talk: TalkItem[]; total: number }
  | { kind: "search"; data: SearchResult; q: string };

interface Props {
  view: View | null;
  onCopy: (text: string) => void;
}

function countLabel(shown: number, total: number) {
  return total > shown ? `显示 ${shown} / 共 ${total}` : `共 ${total}`;
}

function escapeRegExp(text: string) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** 把文本里命中关键词的部分标红（大小写不敏感，匹配全部出现位置）。 */
function Highlight({ text, keyword }: { text: string; keyword?: string }) {
  const needle = keyword?.trim();
  if (!needle || !text) return <>{text}</>;
  const lowerNeedle = needle.toLowerCase();
  const parts = text.split(new RegExp(`(${escapeRegExp(needle)})`, "gi"));
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === lowerNeedle ? (
          <mark className="hl" key={i}>
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}

function NothingCards({
  list,
  total,
  keyword,
  onCopy,
}: {
  list: string[];
  total?: number;
  keyword?: string;
  onCopy: (text: string) => void;
}) {
  return (
    <>
      <div className="section-title">
        土味情话 <span className="count">{countLabel(list.length, total ?? list.length)}</span>
      </div>
      {list.map((s) => (
        <div key={s} className="card" data-text={s} onClick={() => onCopy(s)}>
          <Highlight text={s} keyword={keyword} />
          <span className="copy">点击复制</span>
        </div>
      ))}
    </>
  );
}

function TalkCards({
  list,
  total,
  keyword,
  onCopy,
}: {
  list: TalkItem[];
  total: number;
  keyword?: string;
  onCopy: (text: string) => void;
}) {
  return (
    <>
      <div className="section-title">
        话术 <span className="count">{countLabel(list.length, total)}</span>
      </div>
      {list.map((t) => (
        <div
          key={`${t.title}-${t.category}-${t.content}`}
          className="card"
          data-text={t.content}
          onClick={() => onCopy(t.content)}
        >
          <div className="meta">
            {t.title ? (
              <span>
                <Highlight text={t.title} keyword={keyword} />
              </span>
            ) : null}
            {t.category ? (
              <span className="tag">
                <Highlight text={t.category} keyword={keyword} />
              </span>
            ) : null}
          </div>
          <Highlight text={t.content} keyword={keyword} />
          <span className="copy">点击复制</span>
        </div>
      ))}
    </>
  );
}

export default function ResultList({ view, onCopy }: Props) {
  if (!view) return <div id="results" />;
  if (view.kind === "random") {
    return (
      <div id="results">
        <NothingCards list={view.nothings} onCopy={onCopy} />
      </div>
    );
  }
  if (view.kind === "category") {
    return (
      <div id="results">
        {view.talk.length ? (
          <TalkCards list={view.talk} total={view.total} onCopy={onCopy} />
        ) : (
          <div className="empty">该分类暂无内容</div>
        )}
      </div>
    );
  }
  const { data, q } = view;
  const hasAny = data.nothings.length > 0 || data.talk.length > 0;
  return (
    <div id="results">
      {data.nothings.length > 0 && (
        <NothingCards list={data.nothings} total={data.nothings_total} keyword={q} onCopy={onCopy} />
      )}
      {data.talk.length > 0 && (
        <TalkCards list={data.talk} total={data.talk_total} keyword={q} onCopy={onCopy} />
      )}
      {!hasAny && <div className="empty">没找到包含「{q}」的内容 😢</div>}
    </div>
  );
}
