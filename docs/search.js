"use strict";
const search=document.querySelector("#search"), select=document.querySelector("#tag"), count=document.querySelector("#count"), empty=document.querySelector("#no-match");
const cards=Array.from(document.querySelectorAll(".card"));
if(search&&select){
 const norm=x=>x.normalize("NFKC").toLocaleLowerCase();
 function filter(){const q=norm(search.value).trim();const tag=select.value;let shown=0;
  for(const card of cards){const match=(!q||norm(card.textContent).includes(q))&&(!tag||JSON.parse(card.dataset.tags).includes(tag));card.hidden=!match;if(match)shown++;}
  count.textContent=shown+" "+(shown===1?"note":"notes");empty.hidden=shown!==0||cards.length===0;
 }
 search.addEventListener("input",filter);select.addEventListener("change",filter);
}
