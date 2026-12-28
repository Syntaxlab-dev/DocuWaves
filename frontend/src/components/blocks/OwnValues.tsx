import { useId, useState } from "react";
import { PencilLine } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { setOwnValue, useOwnValues, type ValueField } from "@/lib/ownValues";

/** The fields of a `<!-- values -->` list (see lib/ownValues.ts). */
export function OwnValuesForm({ fields }: { fields: ValueField[] }) {
  const { t } = useI18n();
  return (
    <div className="own-values" role="group" aria-label={t("values.title")}>
      <p className="own-values-title">
        <PencilLine className="h-4 w-4" aria-hidden="true" />
        {t("values.title")}
      </p>
      <div className="own-values-fields">
        {fields.map((field) => (
          <Field key={field.example} field={field} />
        ))}
      </div>
      <p className="own-values-note">{t("values.note")}</p>
    </div>
  );
}

function Field({ field }: { field: ValueField }) {
  const stored = useOwnValues()[field.example] ?? "";
  const [text, setText] = useState(stored);
  const id = useId();
  return (
    <div>
      <label htmlFor={id}>{field.label}</label>
      <input
        id={id}
        value={text}
        placeholder={field.example}
        spellCheck={false}
        autoComplete="off"
        autoCapitalize="none"
        onChange={(e) => {
          setText(e.target.value);
          setOwnValue(field.example, e.target.value);
        }}
      />
    </div>
  );
}
