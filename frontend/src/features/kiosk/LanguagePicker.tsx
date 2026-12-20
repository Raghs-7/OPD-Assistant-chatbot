import { Languages } from "lucide-react";
import { languageNames, type Language } from "../../api/screening";
import { copy } from "./copy";

interface Props {
  language: Language;
  disabled: boolean;
  onChange: (language: Language) => void;
}

export function LanguagePicker({ language, disabled, onChange }: Props) {
  return (
    <label className="language-picker">
      <Languages aria-hidden size={17} />
      <select
        aria-label={copy[language].language}
        value={language}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value as Language)}
      >
        {Object.entries(languageNames).map(([code, name]) => (
          <option key={code} value={code} lang={code}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
