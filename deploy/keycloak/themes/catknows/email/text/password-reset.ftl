<#ftl output_format="plainText">
<#import "../html/template.ftl" as layout>
Someone asked to reset the password of your catknows account. If that was you, pick a new one here:

${layout.tapLink(link)}

The link works for ${linkExpirationFormatter(linkExpiration)}.

Wasn't you? Ignore this mail, your password stays as it is.

catknows - your Skool community, inside your AI
https://catknows.app
