""" Cosa fa:
    riceve la query creata dal primo agente e controllata dal secondo
    blocca ancora una volta per sicurezza qualsiasi query che non sia una SELECT
    si connette al file del db, esegue la query e restituisce i risultati
"""

from crewai.tools import BaseTool
from typing import Type
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3
import time # serve per il tempo massimo della query

# percorso completo del db, come per lo schema in tool_leggi_schema
perc_db = Path(__file__).resolve().parent.parent / "db" / "database_tesi.db" 
# viene così            C:\Users\emidi\...\db\database_tesi.db
  
    # classe formata da un solo field/campo, cioè la query
class SchemaInputQuery(BaseModel): # classe 1
        query: str = Field(description = "La query sql generata e controllata da eseguire sul database SQLite.")

class ToolEseguiQuery(BaseTool): #  classe 2
    # name, description, args_schema sono etichette fisse della classe BaseTool di crewai,che rende la classe ToolEseguiQuery visibile all'LLM, richiamabile, permette di ricevere chiamate e restituire risposte

# in pratica la classe ToolEseguiQuery diventa visibile all'LLM perché eredita la classe BaseTool
    name: str = "tool_esegui_query"
    description: str = "Esegue la query sql sul database. Accetta SOLO query di lettura(che iniziano con SELECT o WITH)."
    args_schema: Type[BaseModel] = SchemaInputQuery # serve a collegare il tool alla prima classe
      # modalità prova per l'agente 2: NON la sceglie l'LLM, la decide il codice (come mode=ro per la sola lettura)
      # qui è False, quindi l'agente 3 esegue normalmente. L'agente 2 usa la classe ToolEseguiQueryProva in fondo al file, dove è True
    solo_prova: bool = False

    def _run(self, query: str) -> str: # funzione che prende in input la stringa della query e restituisce i risultati trovati nel db
        #l'agente 2 passa la query dentro un blocco ```sql ... ``` tolgo i segni del blocco, cosi ho la query pulita da passare all'agente 3
          # l'agente 3 inoltre acetta solo query che iniziano solo per SELECT o WITH 
        query = query.replace("```sql", "").replace("```", "").strip()

        query_pulita = query.upper()
        #strip toglie spazi vuoti a inizio e alla fine
        #upper invece mette in maiuscolo la query

        if not query_pulita.startswith(("SELECT", "WITH")): #se la query non inizia con SELECT, allora torniamo errore
            return "Errore, puoi eseguire SOLO comandi di tipo SELECT per il momento."

        # faccio il try per la connessione al db ed eseguo la query
        try:
              # per usare mode=ro ,sqlite vuole il percorso scritto come indirizzo (file:///C:/...), quindi as_uri() e uri=True
            con = sqlite3.connect(perc_db.as_uri() + "?mode=ro", uri=True) # è la connessione a DB, uri true e mode=ro permettono di aprire il db in sola lettura
            cur = con.cursor()                                              # quindi è una sicurezza in più per NON eseguire query di DML/DDL se gli agenti dovessero farle passare per errore

              # ora la query la prova anche l'agente 2 prima di approvarla, quindi metto un tempo massimo:
              # se dopo 10 secondi sta ancora lavorando sqlite si ferma da solo
            fine = time.time() + 10
            con.set_progress_handler(lambda: time.time() > fine, 10000)

            cur.execute(query) # il cursore prende la query dell'agente e la esegue nel DB

            if self.solo_prova: # prova della query dell'agente 2: gli bastano le colonne, quante righe e le prime 5 per capire se la query è giusta
                colonne = [c[0] for c in cur.description]
                righe = cur.fetchmany(1001) # le conto fino a 1000, oltre dico solo "più di 1000"
                con.close()
                if not righe:
                    return f"Colonne: {colonne}. La query è corretta ma non trova nessuna riga."
                quante = "più di 1000" if len(righe) > 1000 else str(len(righe))
                return f"Colonne: {colonne}. Righe trovate: {quante}. Prime righe: {righe[:5]}"

            risultati = cur.fetchmany(51) # al posto di fetchall prendo al massimo 51 righe giusto per dare un limite (prima di toglerlo, faceva lo stesso LIMIT 100 dell'agente 2 ma dava errori )
            con.close() # chiudo la connessione al db

            if not risultati: #se la lista dei risultati è vuota, allora semplicemente non ci sono risultati per quella query
                return "La query è corretta, ma non ci sono risultati nel db."

            if len(risultati) > 50: # la 51esima riga mi serve solo per sapere che ce ne sono altre e basta
                return str(risultati[:50]) + "\n(mostrate solo le prime 50 righe: la query ne restituisce di più)"

            return str(risultati) # else(implicito) trasformo la lista risultati in testo e lo passo all'agente

        except Exception as e: # se l'agente sbaglia qualcosa salvo l'errore in e
            if "interrupted" in str(e): # è scattato il tempo massimo
                return "Errore: la query ci mette più di 10 secondi ed è stata fermata, deve essere più semplice o avere dei filtri."
            return f"Errore sql:  {str(e)}"

    # stesso tool, stesso nome per l'LLM, ma con la modalità in piu per far fare la prova della query all'agente 2: lo usa SOLO l'agente 2 per controllare la query
class ToolEseguiQueryProva(ToolEseguiQuery):
    description: str = "Prova la query sql sul database e restituisce i nomi delle colonne, quante righe trova e le prime 5. Accetta SOLO query di lettura (che iniziano con SELECT o WITH)."
    solo_prova: bool = True
