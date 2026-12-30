interface Props {
  categories: string[];
  active: string;
  onSelect: (name: string) => void;
}

export default function CategoryChips({ categories, active, onSelect }: Props) {
  return (
    <div className="chips" id="chips">
      {categories.map((name) => (
        <span
          key={name}
          className={`chip${name === active ? " active" : ""}`}
          data-name={name}
          onClick={() => onSelect(name)}
        >
          {name}
        </span>
      ))}
    </div>
  );
}
