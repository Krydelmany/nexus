import type { SyntaxHighlighterProps } from 'react-syntax-highlighter'
import SyntaxHighlighter from 'react-syntax-highlighter/dist/esm/prism-light'
import bash from 'react-syntax-highlighter/dist/esm/languages/prism/bash'
import c from 'react-syntax-highlighter/dist/esm/languages/prism/c'
import cpp from 'react-syntax-highlighter/dist/esm/languages/prism/cpp'
import csharp from 'react-syntax-highlighter/dist/esm/languages/prism/csharp'
import css from 'react-syntax-highlighter/dist/esm/languages/prism/css'
import dart from 'react-syntax-highlighter/dist/esm/languages/prism/dart'
import diff from 'react-syntax-highlighter/dist/esm/languages/prism/diff'
import docker from 'react-syntax-highlighter/dist/esm/languages/prism/docker'
import go from 'react-syntax-highlighter/dist/esm/languages/prism/go'
import graphql from 'react-syntax-highlighter/dist/esm/languages/prism/graphql'
import java from 'react-syntax-highlighter/dist/esm/languages/prism/java'
import javascript from 'react-syntax-highlighter/dist/esm/languages/prism/javascript'
import json from 'react-syntax-highlighter/dist/esm/languages/prism/json'
import jsx from 'react-syntax-highlighter/dist/esm/languages/prism/jsx'
import kotlin from 'react-syntax-highlighter/dist/esm/languages/prism/kotlin'
import julia from 'react-syntax-highlighter/dist/esm/languages/prism/julia'
import markdown from 'react-syntax-highlighter/dist/esm/languages/prism/markdown'
import markup from 'react-syntax-highlighter/dist/esm/languages/prism/markup'
import matlab from 'react-syntax-highlighter/dist/esm/languages/prism/matlab'
import php from 'react-syntax-highlighter/dist/esm/languages/prism/php'
import powershell from 'react-syntax-highlighter/dist/esm/languages/prism/powershell'
import python from 'react-syntax-highlighter/dist/esm/languages/prism/python'
import r from 'react-syntax-highlighter/dist/esm/languages/prism/r'
import ruby from 'react-syntax-highlighter/dist/esm/languages/prism/ruby'
import rust from 'react-syntax-highlighter/dist/esm/languages/prism/rust'
import scala from 'react-syntax-highlighter/dist/esm/languages/prism/scala'
import sql from 'react-syntax-highlighter/dist/esm/languages/prism/sql'
import swift from 'react-syntax-highlighter/dist/esm/languages/prism/swift'
import tsx from 'react-syntax-highlighter/dist/esm/languages/prism/tsx'
import typescript from 'react-syntax-highlighter/dist/esm/languages/prism/typescript'
import yaml from 'react-syntax-highlighter/dist/esm/languages/prism/yaml'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'

const LANGUAGES = {
  bash,
  c,
  cpp,
  csharp,
  css,
  dart,
  diff,
  docker,
  go,
  graphql,
  java,
  javascript,
  json,
  jsx,
  julia,
  kotlin,
  markdown,
  markup,
  matlab,
  php,
  powershell,
  python,
  r,
  ruby,
  rust,
  scala,
  sql,
  swift,
  tsx,
  typescript,
  yaml,
}

for (const [name, grammar] of Object.entries(LANGUAGES)) {
  SyntaxHighlighter.registerLanguage(name, grammar)
}

const LANGUAGE_ALIASES = {
  cs: csharp,
  dockerfile: docker,
  html: markup,
  js: javascript,
  md: markdown,
  ps1: powershell,
  py: python,
  rb: ruby,
  sh: bash,
  shell: bash,
  ts: typescript,
  xml: markup,
  yml: yaml,
}

for (const [name, grammar] of Object.entries(LANGUAGE_ALIASES)) {
  SyntaxHighlighter.registerLanguage(name, grammar)
}

const SYNTAX_THEME = vscDarkPlus as NonNullable<SyntaxHighlighterProps['style']>

export default function SyntaxHighlightedCode({
  code,
  language,
  fontFamily,
}: {
  code: string
  language: string
  fontFamily: string
}) {
  return (
    <SyntaxHighlighter
      style={SYNTAX_THEME}
      language={language}
      PreTag="div"
      customStyle={{
        margin: 0,
        padding: 0,
        background: 'transparent',
        fontSize: 'calc(13px * var(--ui-scale, 1))',
        fontFamily,
      }}
    >
      {code}
    </SyntaxHighlighter>
  )
}
