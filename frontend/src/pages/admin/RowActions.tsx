// What can be done with one project or category in the content tree.
import { ArrowDown, ArrowUp, MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { Menu, menuItemClass } from "@/components/ui/menu";
import { useI18n } from "@/lib/i18n";

/** One "more" button per row instead of four small ones: those covered half
 *  of a nested category's name, and a click meant for the name opened its
 *  form. Moving is here as well as by dragging, for the keyboard and for
 *  touch, where there is no dragging. */
export function RowActions({
  first,
  last,
  onEdit,
  onMove,
  onDelete,
}: {
  first: boolean;
  last: boolean;
  onEdit: () => void;
  onMove: (step: -1 | 1) => void;
  onDelete: () => void;
}) {
  const { t } = useI18n();
  return (
    <span className="hover-reveal tree-actions">
      <Menu
        label={t("admin.more")}
        hideLabel
        icon={<MoreHorizontal className="h-4 w-4" aria-hidden="true" />}
        variant="ghost"
        size="icon"
        align="right"
        className="w-44"
      >
        <button type="button" className={menuItemClass} onClick={onEdit}>
          <Pencil aria-hidden="true" /> {t("admin.edit")}
        </button>
        <button type="button" className={menuItemClass} disabled={first} onClick={() => onMove(-1)}>
          <ArrowUp aria-hidden="true" /> {t("dnd.moveUp")}
        </button>
        <button type="button" className={menuItemClass} disabled={last} onClick={() => onMove(1)}>
          <ArrowDown aria-hidden="true" /> {t("dnd.moveDown")}
        </button>
        <button type="button" className={`${menuItemClass} text-[var(--danger)] [&_svg]:text-[var(--danger)]`} onClick={onDelete}>
          <Trash2 aria-hidden="true" /> {t("admin.delete")}
        </button>
      </Menu>
    </span>
  );
}
