<#-- Shared frame for every mail. Tables and inline styles only: mail apps
     drop <style> blocks, flexbox and web fonts. The dark colours are the
     login theme's (css/catknows.css). -->
<#macro emailLayout>
<!DOCTYPE html>
<html lang="${locale.language}" dir="${(ltr)?then('ltr','rtl')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="supported-color-schemes" content="dark">
<title>catknows</title>
</head>
<body style="margin:0;padding:0;background-color:#0F0E0C;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0F0E0C" style="background-color:#0F0E0C;">
<tr><td align="center" style="padding:32px 16px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px;">
    <tr><td align="center" style="padding:0 0 6px 0;">
      <a href="https://catknows.app" style="text-decoration:none;"><img src="${link?keep_before("/realms/")}${url.resourcesPath}/img/logo.png" width="200" height="80" alt="catknows" style="display:block;border:0;outline:none;width:200px;height:80px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:22px;font-weight:700;color:#F5F0EB;"></a>
    </td></tr>
    <tr><td align="center" style="padding:0 0 20px 0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:20px;font-weight:700;letter-spacing:-0.3px;color:#F5F0EB;">
      catknows
    </td></tr>
    <tr><td bgcolor="#1A1816" style="background-color:#1A1816;border:1px solid #2A2724;border-radius:16px;padding:32px 28px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:16px;line-height:1.55;color:#F5F0EB;">
      <#nested>
    </td></tr>
    <tr><td align="center" style="padding:20px 8px 0 8px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;line-height:1.5;color:#6B6560;">
      catknows &middot; your Skool community, inside your AI<br>
      <a href="https://catknows.app" style="color:#9C9690;text-decoration:underline;">catknows.app</a>
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>
</#macro>

<#-- The link Keycloak builds is ~950 characters with a query string. Mail
     apps that show the text part (web.de shows it by default) made only the
     part before "=" tappable, so the token was lost. The same link as a plain
     path, no "?", "=" or "&", stays tappable to the end (tested in the web.de
     app, 17.12.2026). Caddy turns /v/... back into the real link. Anything
     unexpected falls back to Keycloak's own link. -->
<#function tapLink link>
  <#local marker = "/realms/catknows/login-actions/action-token?">
  <#if !link?contains(marker)><#return link></#if>
  <#local safe = "[A-Za-z0-9._-]+">
  <#local p = {}>
  <#list link?keep_after(marker)?split("&") as pair>
    <#if !pair?keep_after("=")?matches(safe)><#return link></#if>
    <#local p = p + {pair?keep_before("="): pair?keep_after("=")}>
  </#list>
  <#local base = link?keep_before("/realms/") + "/v/">
  <#if !(p.key??)><#return link></#if>
  <#if p?size == 1><#return base + p.key></#if>
  <#if !(p.client_id?? && p.tab_id?? && p.client_data??)><#return link></#if>
  <#local tap = base + p.key + "/" + p.client_id + "/" + p.tab_id + "/" + p.client_data>
  <#if p?size == 4><#return tap></#if>
  <#if p?size == 5 && p.execution??><#return tap + "/" + p.execution></#if>
  <#return link>
</#function>

<#-- One big button plus the same link as a short line of text underneath.
     The visible text is never the raw link. -->
<#macro action link label>
<#local tap = tapLink(link)>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:26px 0 22px 0;">
<tr><td align="center" bgcolor="#E04570" style="background-color:#E04570;border-radius:10px;">
  <a href="${tap}" style="display:inline-block;padding:14px 28px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:16px;font-weight:700;color:#FFFFFF;text-decoration:none;border-radius:10px;">${label}</a>
</td></tr>
</table>
<p style="margin:0 0 18px 0;font-size:13px;color:#9C9690;">Button not working? <a href="${tap}" style="color:#FF5C8A;text-decoration:underline;">Open this link instead</a>.</p>
</#macro>
