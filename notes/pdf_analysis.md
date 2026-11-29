This thing is kinda working but still not enough. like still very noob type shit. run liteparse or whatever you need on the pdfs i say and with the expected output i say then tell me where is this pipeline lacking. (dont try to analyze raw images without running tools thats just waste of tokens)
read notes folder content for previous context, idea.md is my requirements, claude.md and deepseek.md are respective analysis of those llms. design.md is more or less what's going on right now.
read notes/idea.md very carefully.
Can look into other pdfs but use proper tooling so you don't waste tokens reading garbage raw shit.
Plan out the best polished broad pipeline for this app to handle large variety of pdfs without needing to hardcoding many scenarios.


---

## "prototype\test_pdf\Dune by Frank Herbert.pdf"
page 1 is cover so we gonna preserve that and mark as cover so in later flutter app we can show it properly.
page 2 is blank so ignore.
page 3 is toc so also don't include. later to be dynamically made and stored for the app to use.
page 4 is not-main-content so don't include.
page 5 is book title and author so its good to have that.
page 6 is not-main-content so don't include.
page 7 almost blank so ignore.
page 8 just says "Book One DUNE" idk what to do with this.
page 9 is where it begins, at top there is a small text block and below the story begins. both are needed.
then it goes on and on till the end (sample few pages only don't waste token here) regular pages with story content. proper content to element mapping.

## "prototype\test_pdf\UX101 2nd edition.pdf"
page 1 is cover so we gonna preserve that and mark as cover so in later flutter app we can show it properly.
page 2 says the pdf name with author so keep that.
page 3 is blank so skip.
page 4 is optional content, not-main so need to mark this so in app we can make separate UI for this.
page 5 blank so skip.
page 6,7,8 toc so ignore for now.
page 9 blank so skip.
page 10 onwards the main content begins.
page 16, 17, 18, 21, 23, 24, 25, etc there are images there so we have to preserve that as asset then link to it, not mangle it.
page number as extra clutter in footer which we need to detect and filter out.

## "prototype\test_pdf\the_picture_of_dorian_gray.pdf"
page 1 is book name and author.
page 2 is "published by" and other address things, so non-main-content.
page 3 is toc so ignore.
page 4 blank so ignore.
page 5 is introduction so not-main-content.
page 6 and onwards regular text story.
page number as extra clutter in footer which we need to detect and filter out.

## "prototype\test_pdf\the joy of ux.pdf"
page 1 cover.
page 2 is just the pdf name, but page 3 is also the pdf name + author so we only need to show it once.
page 4 metadata bullshit idk what to do with this.
page 5 almost empty so skip.
page 7 to 11 toc so skip.
page 12 says intentionally left blank so same almost empty logic and skip.
page 13 regular heading then para structure.
page 14 is continuation.
page 15 is regular heading and para structure.
page 16 also almost empty so skip.
page 17 has image in background so we definitely don't need that. but we do need to show the texts above, which is 2 level headings and para.
page 18 and onwards regular content with images.
page number and section name as extra clutter in footer which we need to detect and filter out. this section names change every page so need to handle that. liteparse structure hint + repeated on pages should be good signal or not??? whats the best.

## "prototype\test_pdf\Steve_Krug_Don’t_Make_Me_Think.pdf"
page 1 is the pdf name + author name + cover image + "more free book" promotional image at bottom. very dirty very bad structure. big cover image needs to be handled here.
page 2 is the pdf name author bullshit.
page 3, 4 not-main-content.
page 5 is promotional bullshit but we cant handle that, dont try to handle this, just ocr and handle as content or handle image as asset.
page 6 is toc so skip.
page 7 onwards regular content.
page 13 theres a table, need to map the elements properly.
theres the promotional image at bottom in every page, need to filter out.
There's some rogue "-" or dirty formatting all over but can this be cleanly handled locally? or we need llm inference as cleanup crew. idk what to do.


## "prototype\test_pdf\C++ For DUMMIES.pdf"
page 1 cover.
page 2 one image saying the (your pick, the pipeline should be indepentent and proper logic, not hardcoded, a good linear flow may output 2 different results asset or ocr, both are acceptable.) pdf name and author below it.
page 3 blank.
page 4 a duplicate of page 2 so idk don't repeat maybe.
page 5, 7 not-main-content bullshit.
page 6 can handle as regular texts.
page 8 to 17 TOC so skip.
page 18 onwards the main content begins.
page 24 idk check parsed data what should be a clean way to handle this.
page number and pdf name as extra clutter in header which we need to detect and filter out.

## "prototype\test_pdf\Project Mary Hail.pdf"
page 1 cover.
page 2 also an image, maybe cover so just handle as image asset.
page 3 non-main-content.
page 4, 5 TOC so skip.
page 6, 7 image so handle as asset.
page 8 will need ocr to read the "Chapter 1" since it looks like an image to me, I can't select this with mouse. then regular content.
page 9 onwards regular content.

---

I gave all this marking above as a way to figure out a proper flow logic, not to convert the following pdfs like a retard. Plan out the best polished broad pipeline for this app to handle large variety of pdfs without needing to hardcoding many scenarios.

The classification of "not main content" and dynamic TOC are very low priority tasks so should not be focused upon now. focus on actual core parts to make this app. "Not-main-content" showing as regular content for now means no harm, can figure this out later too.

Let's detect out the book/pdf name and author if its there and store that separately in some field and just skip the pages in pdf which mention this. so there needs to be a proper logic which takes out the name,author and shows it separately in app later and in pdf many pages are wasted just saying the name or author or both, just skip those and only show once.

Don't start building without discussing with me first. Anything I missed to guide you formulate a proper plan.