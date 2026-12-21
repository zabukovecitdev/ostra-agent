import { createElement, type ReactNode } from 'react'

/** True when a URL is an absolute http(s) link (relative / protocol-relative rejected). */
export function isSafeHref(href: string): boolean {
  try {
    const url = new URL(href)
    return url.protocol === 'http:' || url.protocol === 'https:'
  } catch {
    return false
  }
}

type InlinePart = string | { type: 'code' | 'bold' | 'italic' | 'link'; text: string; href?: string }

/** Parses a limited inline Markdown subset into typed parts (no HTML). */
export function parseInlineMarkdown(text: string): InlinePart[] {
  const parts: InlinePart[] = []
  const pattern =
    /(`([^`]+)`)|(\*\*([^*]+)\*\*)|(\*([^*]+)\*)|(\[([^\]]+)\]\(([^)]+)\))/g
  let last = 0
  let match: RegExpExecArray | null
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index))
    if (match[2] !== undefined) {
      parts.push({ type: 'code', text: match[2] })
    } else if (match[4] !== undefined) {
      parts.push({ type: 'bold', text: match[4] })
    } else if (match[6] !== undefined) {
      parts.push({ type: 'italic', text: match[6] })
    } else if (match[8] !== undefined && match[9] !== undefined) {
      parts.push({ type: 'link', text: match[8], href: match[9] })
    }
    last = match.index + match[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  return parseInlineMarkdown(text).map((part, i) => {
    const key = `${keyPrefix}-${i}`
    // React text nodes escape angle brackets; keep generics like Vec<String> intact.
    if (typeof part === 'string') return part
    if (part.type === 'code') {
      return (
        <code key={key} className="bg-muted rounded px-1 py-0.5 font-mono text-[0.9em]">
          {part.text}
        </code>
      )
    }
    if (part.type === 'bold') return <strong key={key}>{part.text}</strong>
    if (part.type === 'italic') return <em key={key}>{part.text}</em>
    if (part.type === 'link') {
      if (!part.href || !isSafeHref(part.href)) return <span key={key}>{part.text}</span>
      return (
        <a
          key={key}
          href={part.href}
          target="_blank"
          rel="noopener noreferrer"
          className="text-brand underline-offset-2 hover:underline"
        >
          {part.text}
        </a>
      )
    }
    return null
  })
}

type Block =
  | { type: 'heading'; level: number; text: string }
  | { type: 'paragraph'; text: string }
  | { type: 'blockquote'; text: string }
  | { type: 'code'; text: string }
  | { type: 'ul'; items: string[] }
  | { type: 'ol'; items: string[] }

/** Parses a limited block Markdown subset into typed blocks (no HTML). */
export function parseMarkdownBlocks(markdown: string): Block[] {
  const lines = markdown.replace(/\r\n/g, '\n').split('\n')
  const blocks: Block[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i] ?? ''
    if (!line.trim()) {
      i += 1
      continue
    }
    if (line.startsWith('```')) {
      const chunk: string[] = []
      i += 1
      while (i < lines.length && !(lines[i] ?? '').startsWith('```')) {
        chunk.push(lines[i] ?? '')
        i += 1
      }
      if (i < lines.length) i += 1
      blocks.push({ type: 'code', text: chunk.join('\n') })
      continue
    }
    const heading = /^(#{1,6})\s+(.+)$/.exec(line)
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1]!.length, text: heading[2]!.trim() })
      i += 1
      continue
    }
    if (line.startsWith('> ')) {
      const chunk: string[] = []
      while (i < lines.length && (lines[i] ?? '').startsWith('> ')) {
        chunk.push((lines[i] ?? '').slice(2))
        i += 1
      }
      blocks.push({ type: 'blockquote', text: chunk.join('\n') })
      continue
    }
    if (/^[-*]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^[-*]\s+/.test(lines[i] ?? '')) {
        items.push((lines[i] ?? '').replace(/^[-*]\s+/, ''))
        i += 1
      }
      blocks.push({ type: 'ul', items })
      continue
    }
    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i] ?? '')) {
        items.push((lines[i] ?? '').replace(/^\d+\.\s+/, ''))
        i += 1
      }
      blocks.push({ type: 'ol', items })
      continue
    }
    const chunk: string[] = [line]
    i += 1
    while (
      i < lines.length &&
      (lines[i] ?? '').trim() &&
      !/^(#{1,6})\s+/.test(lines[i] ?? '') &&
      !(lines[i] ?? '').startsWith('```') &&
      !(lines[i] ?? '').startsWith('> ') &&
      !/^[-*]\s+/.test(lines[i] ?? '') &&
      !/^\d+\.\s+/.test(lines[i] ?? '')
    ) {
      chunk.push(lines[i] ?? '')
      i += 1
    }
    blocks.push({ type: 'paragraph', text: chunk.join(' ') })
  }
  return blocks
}

/** Renders crawled Markdown as pure React elements (never via innerHTML). */
export function SafeMarkdown({ markdown }: { markdown: string }) {
  const blocks = parseMarkdownBlocks(markdown)
  return (
    <div className="space-y-3 text-sm leading-relaxed">
      {blocks.map((block, index) => {
        const key = `b-${index}`
        if (block.type === 'heading') {
          // Sit under App <h1> and SourceMarkdownViewer <h2>: #→h3 … ####+→h6.
          const tagLevel = Math.min(6, Math.max(3, block.level + 2))
          const tag = `h${tagLevel}` as keyof HTMLElementTagNameMap
          const className =
            block.level <= 2
              ? 'text-foreground text-lg font-semibold'
              : 'text-foreground text-base font-semibold'
          return createElement(tag, { key, className }, renderInline(block.text, key))
        }
        if (block.type === 'paragraph') {
          return (
            <p key={key} className="text-foreground/90 text-pretty">
              {renderInline(block.text, key)}
            </p>
          )
        }
        if (block.type === 'blockquote') {
          return (
            <blockquote
              key={key}
              className="border-border text-muted-foreground border-l-4 pl-3 italic"
            >
              {renderInline(block.text, key)}
            </blockquote>
          )
        }
        if (block.type === 'code') {
          return (
            <pre
              key={key}
              className="bg-muted overflow-x-auto rounded-lg px-3 py-2 font-mono text-xs"
            >
              <code>{block.text}</code>
            </pre>
          )
        }
        if (block.type === 'ul') {
          return (
            <ul key={key} className="list-disc space-y-1 pl-5">
              {block.items.map((item, itemIndex) => (
                <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
              ))}
            </ul>
          )
        }
        return (
          <ol key={key} className="list-decimal space-y-1 pl-5">
            {block.items.map((item, itemIndex) => (
              <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
            ))}
          </ol>
        )
      })}
    </div>
  )
}
