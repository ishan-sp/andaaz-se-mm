"""Authenticated recipe API.

Wire ``andaaz.api.handler.handler`` to the Cognito-protected HTTP API routes.
Set ``TABLE`` and ``MEDIA_BUCKET``, plus ``STATE_MACHINE_ARN`` when the Standard
workflow is ready. The workflow receives sub, recipeId, title, and languages.
It should update the existing PROCESSING item with status READY or FAILED;
on success, store the serialized Recipe JSON in its ``recipe`` attribute.
"""
