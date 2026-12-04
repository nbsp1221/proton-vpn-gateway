import { CheckIcon, CopyIcon } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from '@/components/ui/input-group';

type CopyFieldProps = {
  value: string;
  label: string;
  prefix?: string;
  copyable?: boolean;
};

export function CopyField({ value, label, prefix, copyable = true }: CopyFieldProps) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<number | null>(null);
  const accessibleLabel = prefix ? `${label} (${prefix})` : label;

  useEffect(
    () => () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    },
    [],
  );

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }

      timerRef.current = window.setTimeout(() => {
        setCopied(false);
      }, 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <InputGroup>
      {prefix && (
        <InputGroupAddon align="inline-start">
          <span className="text-muted-foreground text-xs font-medium">{prefix}</span>
        </InputGroupAddon>
      )}
      <InputGroupInput
        readOnly
        aria-label={accessibleLabel}
        value={value}
        className={
          copyable
            ? 'font-mono text-xs tabular-nums'
            : 'text-muted-foreground font-mono text-xs tabular-nums'
        }
        onFocus={(event) => {
          if (copyable) {
            event.currentTarget.select();
          }
        }}
      />
      {copyable && (
        <InputGroupAddon align="inline-end">
          <InputGroupButton
            size="icon-xs"
            aria-label={t('common.copyLabel', { label: accessibleLabel })}
            onClick={() => {
              void handleCopy();
            }}
          >
            {copied ? <CheckIcon /> : <CopyIcon />}
          </InputGroupButton>
        </InputGroupAddon>
      )}
    </InputGroup>
  );
}
