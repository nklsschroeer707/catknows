<#import "template.ftl" as layout>
<@layout.emailLayout>
<h1 style="margin:0 0 12px 0;font-size:24px;line-height:1.25;font-weight:700;color:#F5F0EB;">New password, coming up</h1>
<p style="margin:0;color:#F5F0EB;">Someone asked to reset the password of your catknows account. If that was you, pick a new one here.</p>
<@layout.action link=link label="Choose a new password" />
<p style="margin:0;font-size:13px;color:#9C9690;">The link works for ${linkExpirationFormatter(linkExpiration)}. Wasn't you? Ignore this mail, your password stays as it is.</p>
</@layout.emailLayout>
