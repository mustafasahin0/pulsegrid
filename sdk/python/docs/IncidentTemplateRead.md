# IncidentTemplateRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | 
**default_message** | **str** |  | 
**default_runbook_id** | **int** |  | 
**default_severity** | **str** |  | 
**default_title** | **str** |  | 
**id** | **int** |  | 
**is_public** | **bool** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_template_read import IncidentTemplateRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentTemplateRead from a JSON string
incident_template_read_instance = IncidentTemplateRead.from_json(json)
# print the JSON string representation of the object
print(IncidentTemplateRead.to_json())

# convert the object into a dict
incident_template_read_dict = incident_template_read_instance.to_dict()
# create an instance of IncidentTemplateRead from a dict
incident_template_read_from_dict = IncidentTemplateRead.from_dict(incident_template_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


