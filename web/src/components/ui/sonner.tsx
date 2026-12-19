import type { CSSProperties } from 'react'
import { Toaster as Sonner, type ToasterProps } from 'sonner'

import { t } from '@/i18n'

/** The toast area, styled with the page's own colours. Follows the system light or dark mode. */
export function Toaster({ toastOptions, ...props }: ToasterProps) {
  return (
    <Sonner
      theme="system"
      position="bottom-center"
      className="toaster group"
      containerAriaLabel={t.notificationsLabel}
      style={
        {
          '--normal-bg': 'var(--popover)',
          '--normal-text': 'var(--popover-foreground)',
          '--normal-border': 'var(--border)',
          '--border-radius': 'var(--radius)',
        } as CSSProperties
      }
      toastOptions={{
        ...toastOptions,
        classNames: {
          toast: 'font-sans shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-12px_rgb(0_0_0/0.18)]',
          description: '!text-muted-foreground',
          icon: 'text-destructive',
          ...toastOptions?.classNames,
        },
      }}
      {...props}
    />
  )
}
