interface Props {
  value: string;
  onChange: (value: string) => void;
  onSearchNow: () => void;
  onRandom: () => void;
}

export default function SearchBar({ value, onChange, onSearchNow, onRandom }: Props) {
  return (
    <div className="searchbar">
      <input
        id="q"
        type="search"
        autoFocus
        placeholder="搜索情话 / 话术，例如：月亮、撩妹…"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") onSearchNow();
        }}
      />
      <button id="random" title="随机来几条" onClick={onRandom}>
        🎲 随机
      </button>
    </div>
  );
}
