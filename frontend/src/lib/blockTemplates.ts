/** What the slash menu inserts for each block of lib/blocks.ts and
 *  lib/blockGroups.ts, and the cheat sheet lists. English like the other
 *  placeholders: the words are there to be replaced. */
export type BlockTemplate = { key: string; words: string; markdown: string };

export const BLOCK_TEMPLATES: BlockTemplate[] = [
  { key: "steps", words: "steps procedure howto", markdown: "<!-- steps -->\n\n1. **First** step\n2. **Second** step\n" },
  {
    key: "cards",
    words: "cards grid overview",
    markdown: "<!-- cards -->\n\n- **[First card](./)** What it is about.\n- **[Second card](./)** What it is about.\n",
  },
  {
    key: "details",
    words: "details fold collapse accordion toggle",
    markdown: "<!-- details -->\n\n#### Title\n\nText that opens on click.\n\n<!-- /details -->\n",
  },
  { key: "faq", words: "faq questions answers", markdown: "<!-- faq -->\n\n#### Question?\n\nAnswer.\n\n<!-- /faq -->\n" },
  {
    key: "columns",
    words: "columns side layout",
    markdown: "<!-- columns -->\n\nLeft\n\n<!-- column -->\n\nRight\n\n<!-- /columns -->\n",
  },
  {
    key: "timeline",
    words: "timeline history milestones roadmap",
    markdown: "<!-- timeline -->\n\n- **January** What happened\n- **March** What came next\n",
  },
  {
    key: "stats",
    words: "stats numbers figures kpi",
    markdown: "<!-- stats -->\n\n- **99.9 %** Uptime\n- **24 h** Response time\n",
  },
  {
    key: "files",
    words: "files folder tree directory",
    markdown: "<!-- files -->\n\n- src\n  - main.py\n- README.md\n",
  },
  {
    key: "definitions",
    words: "definitions terms glossary",
    markdown: "<!-- definitions -->\n\n- **Term**: What it means.\n- **Other term**: What that means.\n",
  },
  {
    key: "checklist",
    words: "checklist todo tasks",
    markdown: "<!-- checklist -->\n\n- [ ] First thing\n- [ ] Second thing\n",
  },
  {
    key: "values",
    words: "values variables placeholder own domain",
    markdown: "<!-- values -->\n\n- **Your domain**: `docs.example.com`\n- **Port**: `8000`\n",
  },
  {
    key: "gallery",
    words: "gallery images screenshots",
    markdown: "<!-- gallery -->\n\n![One](../assets/one.png) ![Two](../assets/two.png)\n",
  },
  {
    key: "compare",
    words: "compare before after slider",
    markdown: "<!-- compare -->\n\n![Before](../assets/before.png) ![After](../assets/after.png)\n",
  },
  { key: "button", words: "button link action", markdown: "<!-- button -->\n\n[Get started](./)\n" },
  {
    key: "video",
    words: "video youtube vimeo peertube",
    markdown: "<!-- video -->\n\n[Title of the video](https://www.youtube.com/watch?v=)\n",
  },
  { key: "csv", words: "csv table data", markdown: "```csv table\nName,Size\nSmall,10\nLarge,20\n```\n" },
  {
    key: "chart",
    words: "chart graph bar line",
    markdown: '```chart bar title="Title"\nMonth,Visits\nJan,120\nFeb,180\n```\n',
  },
  { key: "terminal", words: "terminal shell console command", markdown: "```console\n$ command\noutput\n```\n" },
];
