# Figure pre-submission checklist

- [ ] Every entity/relation has a `source` (page+quote, or file+columns+rows).
- [ ] Entity names match the source exactly; gene/protein/complex kinds are distinct.
- [ ] Arrow type matches the claim: activation / inhibition / binding / modification / transport.
- [ ] Direction and pathway order match the source; feedback loops preserved.
- [ ] Legend lists only the types actually drawn.
- [ ] Axis labels carry units; error bars state SD/SEM and n.
- [ ] `verify.py` reports no fails; text overlap warnings reviewed.
- [ ] SVG text is still `<text>`; PDF fonts embedded; PNG >= 300 dpi.
- [ ] `result.json` mirrors the case `output_contract`; unresolved fields are listed.
