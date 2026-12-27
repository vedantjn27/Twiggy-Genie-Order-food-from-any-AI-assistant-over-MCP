import { Dialog } from "radix-ui";
import type { ReactNode } from "react";
import { Button } from "../components/ui/button";
export function ConfirmDialog({
  title,
  description,
  children,
  action,
  onConfirm,
  onClose,
  busy,
  disabled = false,
}: {
  title: string;
  description: string;
  children?: ReactNode;
  action: string;
  onConfirm: () => void;
  onClose: () => void;
  busy: boolean;
  disabled?: boolean;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content
          className="review cart-dialog"
          onEscapeKeyDown={(e) => {
            if (busy) e.preventDefault();
          }}
          onPointerDownOutside={(e) => {
            if (busy) e.preventDefault();
          }}
        >
          <Dialog.Title>{title}</Dialog.Title>
          <Dialog.Description>{description}</Dialog.Description>
          {children}
          <div className="actions">
            <Button variant="outline" disabled={busy} onClick={onClose}>
              Keep it
            </Button>
            <Button disabled={busy || disabled} onClick={onConfirm}>
              {busy ? "Updating…" : action}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
