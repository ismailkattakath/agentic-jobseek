// Cover letter: the same single-column theme as the résumé (lib.typ), so the letterhead, fonts,
// colours and text-layer rules are one definition. Two build INPUTS, never files in this tree
// (rules/no-data-here.md):
//   resume  the role folder's resume.json: the letterhead (name, contact line) comes from it,
//           so contact details are the master's locked facts, never retyped in a letter
//   letter  {"salutation", "paragraphs": [{"lead"?, "text"}], "closing"}
// scripts/letter-render.sh builds it and writes the .markers sidecar pdf-gate.py needs.
#import "lib.typ": *
#show: setup.with(kind: "Cover Letter")

#let letter-text = sys.inputs.at("letter", default: none)
#assert(letter-text != none, message: "pass --input letter=<cover letter JSON>")
#let L = json(bytes(letter-text))
#assert(L.at("paragraphs", default: ()).len() > 0, message: "letter has no paragraphs")

#header()

// A letter reads in paragraphs: more space between them than the résumé's list rhythm, and the
// same >= space(100) gap under a line that PDFKit needs to keep lines apart (lib.typ).
#set par(spacing: space(300))
#v(space(400))

#L.at("salutation", default: "Dear Hiring Manager,")

#for p in L.paragraphs [
  #if p.at("lead", default: none) != none [*#p.lead* ]#p.text

]

#L.at("closing", default: "Thank you for your consideration.")

#b.at("name", default: "")
