type Props = { kind: "info" | "warning" | "danger"; children: React.ReactNode };

export function Alert({ kind, children }: Props) {
  return (
    <p className={`alert alert-${kind}`} role={kind === "info" ? undefined : "alert"}>
      {children}
    </p>
  );
}
