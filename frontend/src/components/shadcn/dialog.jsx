// shadcn/ui-style Dialog on Radix: focus trap, focus return, Escape and outside click, screen-reader title.
import { useRef } from "react";
import { Dialog as D } from "radix-ui";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

/**
 * Focus goes back to whatever opened the dialog when it closes (WCAG 2.4.3). Radix only does this for a
 * <DialogTrigger>; the app opens most dialogs and sheets from state, so without this focus fell to the page body.
 */
export function useFocusReturn({ onOpenAutoFocus, onCloseAutoFocus }) {
  const opener = useRef(null);
  return {
    onOpenAutoFocus: (e) => { opener.current = document.activeElement; onOpenAutoFocus?.(e); },
    onCloseAutoFocus: (e) => {
      onCloseAutoFocus?.(e);
      if (e.defaultPrevented) return;
      let el = opener.current;
      // The opener can be gone when the dialog changed the screen under it (Edit opens a picture's own view):
      // then start from the top of the page's content rather than the body.
      if (!(el instanceof HTMLElement) || !el.isConnected || el === document.body) {
        el = document.getElementById("main");
        if (!el) return;
        if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
      }
      e.preventDefault();
      el.focus({ preventScroll: true });
    },
  };
}

export function DialogContent({ className, children, hideClose, onOpenAutoFocus, onCloseAutoFocus, ...props }) {
  const focus = useFocusReturn({ onOpenAutoFocus, onCloseAutoFocus });
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-strong/25 backdrop-blur-[2px] data-[state=open]:animate-[appfade_.12s_ease-out]" />
      <D.Content
        className={cn(
          "fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] w-full overflow-y-auto bg-surface pb-[env(safe-area-inset-bottom)] shadow-[var(--shadow-lift)] outline-none sm:pb-0",
          "rounded-t-2xl sm:inset-auto sm:left-1/2 sm:top-1/2 sm:max-w-lg sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-2xl",
          "data-[state=open]:animate-[appfade_.12s_ease-out]",
          className,
        )}
        {...props}
        {...focus}
      >
        {children}
        {!hideClose && (
          <D.Close className="btn-subtle btn-sm absolute right-3 top-3 px-2" aria-label="Close">
            <X className="size-4" />
          </D.Close>
        )}
      </D.Content>
    </D.Portal>
  );
}
export function DialogHeader({ className, ...props }) {
  return <div className={cn("px-5 pb-1 pt-4 pr-12", className)} {...props} />;
}
export function DialogTitle({ className, ...props }) {
  return <D.Title className={cn("text-base font-semibold text-strong", className)} {...props} />;
}
export function DialogDescription({ className, ...props }) {
  return <D.Description className={cn("mt-1 text-sm text-muted", className)} {...props} />;
}
