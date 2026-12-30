interface Props {
  message: string;
}

export default function Toast({ message }: Props) {
  return (
    <div className={`toast${message ? " show" : ""}`} id="toast">
      {message || "已复制"}
    </div>
  );
}
