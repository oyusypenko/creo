# Sourcing rule for examples and pages

A number in an example, template or draft is either a placeholder or sourced.

1. In an example or a template, write `<number from source>`, `<date from
   source>` or `<name from source>`. Never invent a figure, a study, a quote, a
   person or a customer to make an example look real.
2. In a page, a number, a date claim or a superlative needs one of:
   - a confirmed entry of the facts file that states it, or
   - a link to its source in the same paragraph.
3. A source is the page that states the figure. A home page, a search result
   or a memory of an article is not a source.
4. A figure that cannot be traced is removed from the page. If it is a business
   fact the owner may be able to confirm, record it:
   `content add-to-confirm --text "..." --where "..."`.
5. Nothing under "To confirm" is used in a page or stated as fact. Only the
   owner moves an item to the confirmed part.

Before:

> Teams cut setup time by <number from source>% ([source](<source URL>)).

A draft that still holds a placeholder fails `content gate`.
