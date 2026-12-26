import { useState } from 'react'

import { t } from '@/i18n'
import type { CodeBlock } from '@/lib/research'

/**
 * Shows the code blocks and commands of one answer card.
 *
 * @param props.blocks The code blocks to show.
 * @returns One box for each block, or null if there are no blocks.
 */
export function CodeBlocks({ blocks = [] }: { blocks?: CodeBlock[] }) {
  if (!blocks.length) return null

  return (
    <div className="space-y-2">
      {blocks.map((block) => (
        <CodeBox key={block.text} block={block} />
      ))}
    </div>
  )
}

/**
 * Shows one code block with its language and a copy button.
 *
 * Browsers give clipboard access only on HTTPS and localhost. On other pages there is no copy button.
 *
 * @param props.block The code block to show.
 * @returns The box with the code.
 */
function CodeBox({ block }: { block: CodeBlock }) {
  const [copied, setCopied] = useState(false)

  return (
    <div className="border-border bg-muted overflow-hidden rounded-[12px] border">
      <div className="text-muted-foreground flex items-center justify-between px-3.5 pt-2 text-xs">
        <span className="font-mono">{block.language}</span>
        {navigator.clipboard && (
          <button
            type="button"
            onClick={() =>
              void navigator.clipboard.writeText(block.text).then(
                () => setCopied(true),
                () => setCopied(false),
              )
            }
            onBlur={() => setCopied(false)}
            className="hover:text-foreground focus-visible:ring-brand rounded font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none"
          >
            {copied ? t.copied : t.copyMarkdown}
          </button>
        )}
      </div>
      <pre className="text-foreground overflow-x-auto px-3.5 pt-1 pb-3 font-mono text-[13px] leading-relaxed">
        <code>{block.text}</code>
      </pre>
    </div>
  )
}
