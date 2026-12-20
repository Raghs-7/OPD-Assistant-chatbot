import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

export function Modal({
  title,
  closeLabel = "Close",
  children,
  onClose,
}: {
  title: string;
  closeLabel?: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const label = useId();

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={label}
      onCancel={(event) => {
        // Keep the dialog mounted while a destructive action is pending.
        event.preventDefault();
        onClose();
      }}
    >
      <div className="flex items-center justify-between gap-3 mb-4">
        <h2 id={label} className="text-xl font-bold tracking-tight">
          {title}
        </h2>
        <button className="icon-btn" onClick={onClose} aria-label={closeLabel}>
          <X size={21} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
