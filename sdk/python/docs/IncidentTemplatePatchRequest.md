# IncidentTemplatePatchRequest

Partial update — only the provided fields change.  ``default_message`` and ``default_runbook_id`` are nullable columns, so an explicit ``null`` clears them. Every other column is NOT NULL, so an explicit ``null`` is rejected (toggling means sending ``false``/``true``).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**default_message** | **str** |  | [optional] 
**default_runbook_id** | **int** |  | [optional] 
**default_severity** | **str** |  | [optional] 
**default_title** | **str** |  | [optional] 
**is_public** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 
**slug** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.incident_template_patch_request import IncidentTemplatePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentTemplatePatchRequest from a JSON string
incident_template_patch_request_instance = IncidentTemplatePatchRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentTemplatePatchRequest.to_json())

# convert the object into a dict
incident_template_patch_request_dict = incident_template_patch_request_instance.to_dict()
# create an instance of IncidentTemplatePatchRequest from a dict
incident_template_patch_request_from_dict = IncidentTemplatePatchRequest.from_dict(incident_template_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


