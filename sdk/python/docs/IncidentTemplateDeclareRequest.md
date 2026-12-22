# IncidentTemplateDeclareRequest

Per-call overrides for a quick-declare; anything omitted falls back to the template's defaults.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**is_public** | **bool** |  | [optional] 
**message** | **str** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**severity** | **str** |  | [optional] 
**title** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.incident_template_declare_request import IncidentTemplateDeclareRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentTemplateDeclareRequest from a JSON string
incident_template_declare_request_instance = IncidentTemplateDeclareRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentTemplateDeclareRequest.to_json())

# convert the object into a dict
incident_template_declare_request_dict = incident_template_declare_request_instance.to_dict()
# create an instance of IncidentTemplateDeclareRequest from a dict
incident_template_declare_request_from_dict = IncidentTemplateDeclareRequest.from_dict(incident_template_declare_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


