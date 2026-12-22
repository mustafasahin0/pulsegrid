# IncidentTemplateCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**default_message** | **str** |  | [optional] 
**default_runbook_id** | **int** |  | [optional] 
**default_severity** | **str** |  | [optional] [default to 'major']
**default_title** | **str** |  | 
**is_public** | **bool** |  | [optional] [default to True]
**name** | **str** |  | 
**slug** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.incident_template_create_request import IncidentTemplateCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentTemplateCreateRequest from a JSON string
incident_template_create_request_instance = IncidentTemplateCreateRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentTemplateCreateRequest.to_json())

# convert the object into a dict
incident_template_create_request_dict = incident_template_create_request_instance.to_dict()
# create an instance of IncidentTemplateCreateRequest from a dict
incident_template_create_request_from_dict = IncidentTemplateCreateRequest.from_dict(incident_template_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


