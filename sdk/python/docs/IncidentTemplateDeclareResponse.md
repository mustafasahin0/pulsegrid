# IncidentTemplateDeclareResponse

Result of a quick-declare: the incident, plus the attached run run (when the template had a default runbook).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**incident** | [**IncidentRead**](IncidentRead.md) |  | 
**runbook_run_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_template_declare_response import IncidentTemplateDeclareResponse

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentTemplateDeclareResponse from a JSON string
incident_template_declare_response_instance = IncidentTemplateDeclareResponse.from_json(json)
# print the JSON string representation of the object
print(IncidentTemplateDeclareResponse.to_json())

# convert the object into a dict
incident_template_declare_response_dict = incident_template_declare_response_instance.to_dict()
# create an instance of IncidentTemplateDeclareResponse from a dict
incident_template_declare_response_from_dict = IncidentTemplateDeclareResponse.from_dict(incident_template_declare_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


