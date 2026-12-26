import Markdown, { type Components } from 'react-markdown'

import { isSafeHref } from '@/lib/url'

const components: Components = {
  h1: 'h3',
  h2: 'h4',
  h3: 'h5',
  h4: 'h6',
  h5: 'h6',
  h6: 'h6',
  a: SafeLink,
}

/**
 * Shows the Markdown of a crawled page. HTML in the Markdown is shown as text.
 *
 * @param props - `markdown` is the text of the page.
 * @returns The formatted text.
 */
export function SafeMarkdown({ markdown }: { markdown: string }) {
  return (
    <div className="text-foreground/90 [&_blockquote]:border-border [&_blockquote]:text-muted-foreground [&_:is(h3,h4,h5,h6)]:text-foreground [&_:not(pre)>code]:bg-muted [&_pre]:bg-muted space-y-3 text-sm leading-relaxed [&_:is(h3,h4)]:text-lg [&_:is(h3,h4,h5,h6)]:font-semibold [&_:is(h5,h6)]:text-base [&_:is(ol,ul)]:space-y-1 [&_:is(ol,ul)]:pl-5 [&_:not(pre)>code]:rounded [&_:not(pre)>code]:px-1 [&_:not(pre)>code]:py-0.5 [&_:not(pre)>code]:text-[0.9em] [&_blockquote]:border-l-4 [&_blockquote]:pl-3 [&_blockquote]:italic [&_code]:font-mono [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:px-3 [&_pre]:py-2 [&_pre]:text-xs [&_ul]:list-disc">
      <Markdown components={components} disallowedElements={['img']}>
        {markdown}
      </Markdown>
    </div>
  )
}

/**
 * Shows a link that opens in a new tab. An unsafe link is shown as text.
 *
 * @param props - The attributes of the link from the Markdown.
 * @returns The link or the text.
 */
function SafeLink({ href = '', children }: React.ComponentProps<'a'>) {
  if (!isSafeHref(href)) return <span>{children}</span>

  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-brand underline-offset-2 hover:underline">
      {children}
    </a>
  )
}
