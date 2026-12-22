# RevisionDiffResponse

Field-level diff between two revisions of one monitor.  ``changes`` lists only the fields whose values differ (in ``MONITOR_CONFIG_FIELDS`` order); an empty list means the two revisions describe the same configuration.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**changes** | [**List[RevisionDiffChange]**](RevisionDiffChange.md) |  | 
**from_revision_id** | **int** |  | 
**from_version** | **int** |  | 
**monitor_id** | **int** |  | 
**to_revision_id** | **int** |  | 
**to_version** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.revision_diff_response import RevisionDiffResponse

# TODO update the JSON string below
json = "{}"
# create an instance of RevisionDiffResponse from a JSON string
revision_diff_response_instance = RevisionDiffResponse.from_json(json)
# print the JSON string representation of the object
print(RevisionDiffResponse.to_json())

# convert the object into a dict
revision_diff_response_dict = revision_diff_response_instance.to_dict()
# create an instance of RevisionDiffResponse from a dict
revision_diff_response_from_dict = RevisionDiffResponse.from_dict(revision_diff_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


