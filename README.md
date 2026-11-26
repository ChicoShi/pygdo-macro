# pygdo-macro

Ein persönliches Kürzel führt bis zu 20 gespeicherte Dog-Befehle der Reihe nach aus. Beispiel mit zwei vorhandenen Mira-Methoden:

~~~text
$macro.load morning
$macro.add mira.teams
$macro.add mira.team $1
$macro.preview
$macro.save
$morning "Team Chico"
~~~

Der letzte Aufruf übergibt den zusammenhängenden Text als erstes Argument. Für die Suche nach dem Team Chico wäre der Aufruf entsprechend `$morning Chico`. Verwende das Befehlspräfix des jeweiligen Chats.

## Bearbeiten

Ein Bearbeitungsslot gehört zum effektiven Dog-Benutzer. Verknüpfte Konten und Connectoren verwenden den Slot derselben Dog-Instanz gemeinsam. Ein erneutes Laden desselben Namens setzt den Entwurf fort. Beim Wechsel eines ungesicherten Entwurfs fordert Dog zum Speichern oder Verwerfen auf. Die gespeicherte Version bleibt bis zum Speichern aufrufbar.

| Befehl | Wirkung |
| --- | --- |
| macro.load NAME | Vorhandene Definition laden oder leer beginnen |
| macro.add BEFEHL ARGUMENTE | Einen installierten Befehl mit Positionsargumenten anhängen |
| macro.preview | Entwurf mit nummerierten Schritten privat anzeigen |
| macro.save / macro.discard | Entwurf speichern bzw. verwerfen und Slot schließen |
| macro.list / macro.show NAME | Eigene Namen bzw. gespeicherte Schritte privat anzeigen |
| macro.visible NAME 0 oder 1 | Einsicht für andere erlauben (anfangs 0) |
| macro.show NAME BESITZER-ID | Sichtbare Definition eines anderen Dog-Benutzers ansehen |
| macro.enabled NAME 0 oder 1 | Eigenen Aufruf deaktivieren oder aktivieren (anfangs 1) |
| macro.del NAME | Eigene gespeicherte Definition löschen |

## Ausführung und Grenzen

Echte Dog-Befehle haben beim Laden und beim Aufruf Vorrang. Die Vorschau bleibt bei einem späteren Namenskonflikt über `macro.show` erreichbar. Eigene Definitionen liegen unter `protected/macro/`. Dog sendet Editorantworten privat über den verwendeten Connector. Eine in einer Gruppe eingegebene Befehlszeile ist dort bereits sichtbar.

Jeder Schritt speichert den Zielnamen und getrennte Positionsargumente. Ein Platzhalter wie `$1` belegt einen ganzen Argumentplatz. Platzhalter werden vor Schritt eins auf Vollständigkeit geprüft. Der Runner löst den Zielbefehl bei jedem Schritt neu auf und prüft die Berechtigungen im aktuellen Benutzer- und Kanalkontext. Der Zielbefehl bestimmt die Ausgabe. Bei einem erkannten Fehler endet die Folge. Erfolgreich ausgeführte Schritte bleiben wirksam. Nach einer unterbrochenen Zustellung kann der zuletzt begonnene Schritt bereits gewirkt haben.

Diese erste Fassung unterstützt Positionsargumente und gewöhnliche Dog-Befehle. Makroverschachtelung, Zeitplanung und Ereignistrigger sind außerhalb des Umfangs. Fehler, die ein Zielbefehl ausschließlich als gewöhnlichen Erfolgstext meldet, kann Dog nicht automatisch klassifizieren.

## Integration und Prüfung

Das Modul nach dem üblichen PyGDO-Modulablauf als `gdo/macro` bereitstellen. Die Integration verwendet das `new_message`-Ereignis vor dem CLI-Parser. Die Tests laden den Modulcode isoliert. Im Python-Umfeld des PyGDO-Checkouts:

~~~sh
PYTHONPATH=/pfad/zu/pygdo python3 -m unittest discover -s tests -v
~~~

Die Tests durchlaufen Dog-Nachrichten, Parser und Methoden. Datenbank des Kerns, Berechtigungsentscheidungen der Testbefehle und Zustellung werden kontrolliert simuliert. Ein Connector-Test auf einem Teamserver ist separat erforderlich.
